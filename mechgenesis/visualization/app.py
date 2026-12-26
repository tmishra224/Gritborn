"""The window: owns the experiment on show and switches between the screens.

Home offers ready-made evolutions and saved runs, Create starts a new one, Explore shows one simply, and
the Laboratory shows the same one with every setting and measurement.
"""
from __future__ import annotations

import os
import sys
from contextlib import suppress
from pathlib import Path

import pygame

from .. import NAME
from ..core.config import ExperimentConfig
from ..physics.world import TrialResult
from ..storage.library import EXAMPLES, Entry, Library, folder_title, title_of
from .explore import Explore
from .home import Create, Home
from .inspector import Selection
from .lab import Lab
from .laboratory import Laboratory
from .renderer import Viewer
from .widgets import BACKGROUND, INK, LINE, RAISED, Canvas, Rect

SMALLEST = (700, 600)              # logical pixels; the window cannot be made smaller
SWARM = 10
STIR, REFRESH = 0.5, 0.1           # s, how long everything is drawn after a change, and how often without one


class App:
    def __init__(self, cfg: ExperimentConfig | None = None, resume: str | None = None,
                 workers: int | None = None, size: tuple[int, int] | None = None,
                 runs: str = "runs", scale: float | None = None, examples: Path = EXAMPLES) -> None:
        # Without this, Windows draws at low resolution and stretches the picture, blurring the text.
        os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")
        pygame.init()
        self.fixed_scale = scale
        k = self._screen_scale(None)
        if size is None:               # leave room for the title bar and taskbar
            w, h = pygame.display.get_desktop_sizes()[0]
            size = min(1480, int(w / k) - 20), min(900, int(h / k) - 90)
        self.window = pygame.Window(NAME, (round(size[0] * k), round(size[1] * k)), resizable=True)
        self.window.minimum_size = round(SMALLEST[0] * k), round(SMALLEST[1] * k)
        self.canvas = Canvas(self.window.get_surface(), k)
        self.clock = pygame.time.Clock()

        self.base = cfg or ExperimentConfig()          # what new experiments start from
        self.lab = Lab(self.base.copy(), workers, runs)
        self.library = Library(runs, examples)
        self.viewer = Viewer(observe=True)
        self.selection: Selection | None = None
        self.auto = True               # keep showing the newest best machine
        self.swarm = False
        self.selected_generation: int | None = None
        # The lab thread may put another experiment in `lab.evo` at any moment. The interface uses
        # `evo`, which changes only between frames, so that one frame never mixes two experiments.
        self.evo = self.lab.evo
        self.shown_generation = -1
        self.title = title_of(self.base.name, self.base.seed)
        self._opened = False           # showing an opened evolution, which keeps the title of its card
        self.opening = False           # a file is being read, or a new experiment set up
        self.message, self.message_left = "", 0.0
        self.seconds, self._pointing = 0.0, False
        self._stir, self._since, self._shown = STIR, 0.0, ()
        self._announced = ""
        self._reported = ""            # the latest failure shown to the person
        self._measured: dict[int, TrialResult] = {}

        self.home, self.create = Home(self), Create(self)
        self.explore, self.laboratory = Explore(self), Laboratory(self)
        self.screen = self.home
        if resume:
            self.open(Entry(Path(resume), folder_title(Path(resume).parent.name)))
        elif cfg is not None and cfg != ExperimentConfig():
            self.screen = self.laboratory              # someone who brings a configuration wants the lab

    # -- moving between screens ---------------------------------------------------------

    def go(self, screen) -> None:
        self.screen = screen
        if screen is self.home:
            self.lab.pause()                            # also saves
            self.explore.stop_tour()
            self.library.refresh()

    def open(self, entry: Entry) -> None:
        self.lab.failed, self.opening = False, True
        self.lab.load(entry.path, entry.example)
        self.title, self._opened = entry.title, True
        self.screen = self.explore

    def begin(self, cfg: ExperimentConfig, run: bool = True) -> None:
        """Start a new experiment, tested and mutated by today's rules even if an old save was open."""
        cfg = cfg.copy()
        cfg.challenge.starts = self.base.challenge.starts
        cfg.challenge.proof_starts = self.base.challenge.proof_starts
        cfg.evolution.lean = self.base.evolution.lean
        cfg.fitness.mass, cfg.fitness.complexity = self.base.fitness.mass, self.base.fitness.complexity
        self.lab.failed, self.opening = False, True
        self.lab.restart(cfg, run)
        self.title, self._opened = title_of(cfg.name, cfg.seed), False

    def say(self, message: str, seconds: float = 5.0) -> None:
        self.message, self.message_left = message, seconds

    # -- the machine on show ------------------------------------------------------------

    def select(self, organism: int, auto: bool = False) -> None:
        """Inspect and replay one organism."""
        evo = self.evo
        record = evo.lineage.records.get(organism)
        if record is None or record.genome is None:
            return
        evaluation = next((i.evaluation for i in evo.population if i.id == organism), None)
        self.swarm, self.auto, self.selected_generation = False, auto, None
        self.selection = Selection(record, record.genome, evaluation)
        self.laboratory.inspector.select(self.selection)
        self.viewer.show([record.genome], evo.cfg)

    def show_best(self) -> None:
        if self.evo.champions:
            self.select(self.evo.champions[-1], auto=True)

    def show_swarm(self) -> None:
        top = self.evo.population[:SWARM]
        if top:
            self.select(top[0].id, auto=True)
            self.swarm = True
            self.viewer.show([i.genome for i in top], self.evo.cfg)

    def select_generation(self, g: int) -> None:
        champions = self.evo.champions
        if champions:
            g = min(len(champions) - 1, max(0, g))
            if g != self.selected_generation:
                self.select(champions[g])
                self.selected_generation = g

    @property
    def generation(self) -> int:
        """The moment on show: a chosen generation, the birth of a chosen machine, or the newest one."""
        newest = len(self.evo.history) - 1       # written last, so everything else is there too
        if self.selected_generation is not None:
            return self.selected_generation
        s = self.selection
        if s and not self.auto and s.record.id != self.evo.champions[-1]:
            return min(newest, s.record.born)
        return newest

    def measured(self) -> TrialResult | None:
        """What the selected machine does in the world as it is now, from the first start."""
        s = self.selection
        if s is None:
            return None
        if s.evaluation:
            return s.evaluation.main
        if s.record.id not in self._measured:
            again = Viewer()
            again.show([s.genome], self.evo.cfg)
            self._measured[s.record.id] = again.leader.run()
        return self._measured[s.record.id]

    def _track_progress(self) -> None:
        """React to new generations, and to a replaced experiment."""
        lab, evo = self.lab, self.lab.evo
        if self.opening and lab.failed:                 # an unreadable file, for example
            self.opening = False
            self.say(f"That could not be opened. {lab.message}", 8)
            self.go(self.home)
        elif lab.failed and lab.message != self._reported:      # a full disk, for example
            self._reported = lab.message
            self.say(f"Evolution stopped because of a problem. {lab.message}", 12)
        if evo is not self.evo:
            self.evo, self.shown_generation, self.opening = evo, -1, False
            self.auto, self.swarm, self.selection = True, False, None
            self.selected_generation = None
            self._measured.clear()
            self.viewer.trials, self.viewer.genomes = [], []
            self.laboratory.renew()
        if lab.copied != self._announced:
            self._announced = lab.copied
            self.title, self._opened = title_of(lab.copied, evo.cfg.seed), False
            self.say(f"This is now your own copy, \"{self.title}\". The original stays as it was.", 7)
        if not self._opened and not self.opening:       # it gets a number once it turns out that its name is taken
            self.title = title_of(evo.cfg.name, evo.cfg.seed)
        if not self.auto or not evo.champions or len(evo.history) == self.shown_generation + 1:
            return
        # Let a replay finish before moving on, unless nothing is playing.
        if self.viewer.trials and self.viewer.plays == 0 and not self.viewer.leader.done:
            return
        self.shown_generation = len(evo.history) - 1
        self._measured.clear()                          # the world may have been changed
        if self.swarm:
            self.show_swarm()
        elif not self.selection or self.selection.record.id != evo.champions[-1]:
            self.show_best()

    # -- events -------------------------------------------------------------------------

    def mouse(self) -> tuple[int, int]:
        x, y = pygame.mouse.get_pos()
        return int(x / self.canvas.scale), int(y / self.canvas.scale)

    def handle(self, event: pygame.event.Event) -> bool:
        """Process one event, given in window pixels. Returns False when the window should close."""
        if event.type in (pygame.QUIT, pygame.WINDOWCLOSE):
            return False
        k = self.canvas.scale
        if k != 1 and hasattr(event, "pos"):
            moved = {name: tuple(v / k for v in getattr(event, name))
                     for name in ("pos", "rel") if hasattr(event, name)}
            event = pygame.event.Event(event.type, {**event.dict, **moved})
        typing = self.screen is self.create and self.create.seed.active
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE and not typing:
            self.go({self.laboratory: self.explore}.get(self.screen, self.home))
        else:
            self.screen.handle(event)
        return True

    # -- drawing --------------------------------------------------------------------------

    def _screen_scale(self, window) -> float:
        if self.fixed_scale:
            return self.fixed_scale
        if sys.platform == "win32" and pygame.display.get_driver() == "windows":
            import ctypes
            user = ctypes.windll.user32
            dpi = user.GetDpiForWindow(window.handle) if window else user.GetDpiForSystem()
            return max(1.0, dpi / 96)
        return 1.0

    def _whole(self, seconds: float, touched: bool) -> bool:
        """Whether to draw everything, or only the part with the moving machine.

        The rest rarely changes and costs more than half of a picture, which a laptop on battery cannot afford 60
        times a second. It is drawn for a moment after every change, so that buttons light up smoothly.
        """
        e = self.evo
        shown = (id(self.screen), id(e), id(self.selection), self.generation if e.champions else -1, len(e.history),
                 self.lab.running, self.lab.failed, self.lab.message, self.opening, self.title, self.window.size)
        if touched or shown != self._shown:
            self._shown, self._stir = shown, STIR
        self._stir, self._since = self._stir - seconds, self._since + seconds
        return self._stir > 0 or self._since >= REFRESH or self.message_left > 0 or not hasattr(self.screen, "draw_moving")

    def draw(self, whole: bool = True) -> None:
        k = self._screen_scale(self.window)
        if k != self.canvas.scale:                      # moved to a screen of another density
            self.canvas = Canvas(self.window.get_surface(), k)
            self.window.minimum_size = round(SMALLEST[0] * k), round(SMALLEST[1] * k)
        c = self.canvas
        c.surface = self.window.get_surface()
        c.tick(self.seconds)
        if not whole:
            self.screen.draw_moving(c, self.mouse())
            return
        self._since = 0.0
        c.surface.fill(BACKGROUND)
        self.screen.draw(c, self.mouse())
        if c.pointing != self._pointing:
            self._pointing = c.pointing
            with suppress(pygame.error):                # not every system has these cursors
                pygame.mouse.set_cursor(pygame.SYSTEM_CURSOR_HAND if c.pointing else pygame.SYSTEM_CURSOR_ARROW)
        if self.message_left > 0:
            w, h = c.size
            width = min(w - 40, int(c.width(self.message, "body")) + 40)
            box = Rect((w - width) // 2, h - 66, width, 44)
            c.panel(box, RAISED, LINE)
            c.label(box, self.message, "body", INK, pad=16)

    def frame(self, seconds: float, sparing: bool = False, touched: bool = False) -> None:
        """One picture. A `sparing` one leaves out what has not changed; `touched` says that the person did something."""
        self._track_progress()
        self.seconds = seconds
        self.message_left -= seconds
        self.screen.update(seconds)
        self.draw(self._whole(seconds, touched) or not sparing)

    def turn(self) -> bool:
        """Wait for the next picture, take in what the person did, and show it. False when the window should close."""
        seconds, events = self.clock.tick(60) / 1000, pygame.event.get()
        alive = all([self.handle(event) for event in events])
        self.frame(seconds, sparing=True, touched=bool(events))
        self.window.flip()
        return alive

    def run(self) -> None:
        try:
            while self.turn():
                pass
        finally:
            self.close()

    def close(self) -> None:
        self.lab.close()                                # saves whatever is unsaved
        pygame.quit()
