"""Viewport: draws live trials. Reads physics state, never writes it."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, replace

from ..challenges.base import make_challenge
from ..core.config import MATERIALS, ExperimentConfig
from ..genetics.genome import Genome
from ..physics.habits import Habits
from ..physics.world import Trial
from .widgets import ACCENT, BACKGROUND, CORNER, GOOD, INK, MUTED, SENSE, Canvas, Rect, mix

#: Four tones of silver, told apart by lightness. The hints of warm and blue are only hints.
MATERIAL_COLORS = dict(zip(MATERIALS, ((198, 197, 193), (156, 167, 181), (112, 121, 131), (238, 241, 243))))


@dataclass(frozen=True)
class Scenery:
    """The look of a world. The sky tells its gravity. Green ground has grip, and pale ground is slippery."""
    high: tuple[int, int, int]
    low: tuple[int, int, int]
    ground: tuple[int, int, int] = (10, 46, 32)
    edge: tuple[int, int, int] = GOOD
    stars: bool = False


def scenery(cfg: ExperimentConfig) -> Scenery:
    g = cfg.physics.gravity
    if g < 2.5:
        look = Scenery((4, 4, 6), (58, 60, 68), stars=True)
    elif g < 6:
        look = Scenery((26, 12, 12), (138, 64, 42))
    elif g < 15:
        look = Scenery((12, 16, 28), (66, 88, 124))
    else:
        look = Scenery((16, 10, 30), (84, 58, 132))
    if cfg.physics.friction < 0.3:
        look = replace(look, ground=(38, 62, 80), edge=(222, 244, 255))
    return look


#: Points of a circle, five to each quarter, from which rounded corners are made.
ROUND = [(math.cos(a), math.sin(a)) for a in (math.radians(90 * q + 1 + 22 * k) for q in range(4) for k in range(5))]


class Viewer:
    """Plays one or more organisms side by side in independent worlds."""
    HOLD = 1.5                        # s the final pose stays on screen before replaying

    def __init__(self, observe: bool = False) -> None:
        self.observe = observe            # count the leader's feet and jumps while it plays
        self.habits: Habits | None = None
        self._seen: Habits | None = None  # from a whole run, which every replay repeats exactly
        self.trials: list[Trial] = []
        self.trails: list[list[tuple[float, float]]] = []
        self.genomes: list[Genome] = []
        self.cfg = ExperimentConfig()
        self.speed, self.playing, self.follow = 1.0, True, True
        self.show_forces, self.show_trail, self.show_collision = False, True, False
        self.scale, self.camera = 170.0, [1.0, 0.45]
        self.zoomed = False               # the person chose a scale; until then it fits the machine
        self.look = scenery(self.cfg)
        self._debt, self._held, self.plays = 0.0, 0.0, 0
        self._peak = 0.0                  # m, highest the machine on show has been

    def show(self, genomes: list[Genome], cfg: ExperimentConfig) -> None:
        self.genomes, self.cfg, self.plays = genomes, cfg.copy(), 0
        self._seen, self._peak = None, 0.0
        self.look = scenery(cfg)
        self.replay()

    def replay(self) -> None:
        challenge = make_challenge(self.cfg)
        scenario = challenge.scenarios()[0]
        self.trials = [Trial(g, self.cfg, challenge, scenario) for g in self.genomes]
        self.trails = [[] for _ in self.trials]
        self.habits = self._seen or (Habits(self.trials[0]) if self.observe and self.trials else None)
        self._debt = self._held = 0.0
        if self.follow and self.trials:   # start where the machine is, rather than sweeping back to it
            self.camera = [self.trials[0].com()[0], self.camera[1]]

    @property
    def leader(self) -> Trial | None:
        return self.trials[0] if self.trials else None

    def update(self, seconds: float) -> None:
        if not self.trials or not self.playing:
            return
        if all(t.done for t in self.trials):
            self._held += seconds
            if self._held > self.HOLD:
                self.plays += 1
                self.replay()
            return
        self._debt += min(seconds, 0.1) * self.speed
        dt, deadline = self.trials[0].dt, time.perf_counter() + 0.014
        while self._debt >= dt:
            self._debt -= dt
            for trial, trail in zip(self.trials, self.trails):
                trial.step()
                if trial.steps % 12 == 0 and not trial.done:
                    trail.append(trial.com())
            if self.habits and not self._seen:
                self.habits.watch()
                if self.trials[0].done:
                    self._seen = self.habits
            if time.perf_counter() > deadline:      # play slower instead of freezing, but make up for a short pause
                self._debt = min(self._debt, 0.1 * self.speed)
                break

    def zoom(self, factor: float) -> None:
        self.scale, self.zoomed = min(900.0, max(25.0, self.scale * factor)), True

    def _fit(self, r: Rect, header: int, below: int) -> None:
        """A machine should take up about a fifth of the width, whatever its size, and all of a jump be seen."""
        size = max(0.5, 1.1 * self.trials[0].phenotype.reach)
        wanted = min(360.0, 0.55 * r.height / size, 0.21 * r.width / size)
        wanted = max(80.0, wanted)
        if self._jumps():
            self._peak = max(self._peak, self.trials[0].com()[1] + size / 2)
            wanted = min(wanted, (r.height - header - below) / (self._peak + 0.05))
        self.scale += (wanted - self.scale) * (0.15 if self.trials[0].steps else 1.0)

    def _jumps(self) -> bool:
        return bool(self.trials) and self.trials[0].challenge.vertical

    def pan(self, dx: float, dy: float) -> None:
        self.follow = False
        self.camera[0] -= dx / self.scale
        self.camera[1] += dy / self.scale

    def draw(self, c: Canvas, r: Rect, header: int = 0, plain: bool = False,
             radius: int = CORNER, behind=BACKGROUND, corners: str = "all", instruments: bool = False) -> None:
        """Draw into `r`, keeping the world clear of the `header` pixels of text at its top.

        `plain` leaves out the posts and the labels, for small previews. `instruments` adds what only the
        Lab needs: every joint in full view, the centre of mass and the start.
        """
        c.clip(r)
        c.gradient(r, self.look.high, self.look.low)
        if self.trials:
            below = 16 if plain else 52              # pixels of ground to keep in view
            if not self.zoomed:
                self._fit(r, header, below)
            if self.follow:
                x, y = max((t.com() for t in self.trials), key=lambda p: p[0])
                self.camera[0] += (x - self.camera[0]) * 0.12
                tall = r.height - header
                ground = max(-0.3, self.trials[0].scenario.terrain.height(x))
                lowest = ground + (0.38 * tall - below) / self.scale
                aim = min(lowest, y + min(0.3, 0.12 * tall / self.scale))
                self.camera[1] += (aim - self.camera[1]) * 0.12
                if self._jumps() or not self.trials[0].steps:
                    self.camera[1] = lowest if self._jumps() else aim
                self.camera[1] = min(self.camera[1], lowest + 0.8 * below / self.scale)      # never out of view

            # An earthquake is seen as the ground swaying against the hills.
            sway = [0.006 * a * self.scale for a in self.trials[0].sway]

            def screen(p) -> tuple[float, float]:
                return (r.centerx + (p[0] - self.camera[0]) * self.scale - sway[0],
                        r.y + header + 0.62 * (r.height - header) - (p[1] - self.camera[1]) * self.scale + sway[1])
            half = (r.width / 2 + abs(sway[0])) / self.scale
            left, right = self.camera[0] - half, self.camera[0] + half
            self._draw_distance(c, r, screen((0, 0))[1] - sway[1])
            self._draw_world(c, r, screen, left, right, r.y + header, plain, instruments)
            for i in reversed(range(len(self.trials))):
                self._draw_organism(c, screen, self.trials[i], self.trails[i], faded=i > 0, plain=plain,
                                    instruments=instruments)
        c.clip(None)
        c.round_off(r, radius, behind, corners)

    def _draw_distance(self, c: Canvas, r: Rect, base: float) -> None:
        """Stars and far hills. Scenery only: nothing here can be touched by a machine."""
        look = self.look
        if look.stars:
            for i in range(40):
                x = r.x + (i * 0.6180339 % 1) * r.width
                y = r.y + (i * 0.4142136 % 1) * r.height * 0.55
                c.circle(mix(look.high, INK, 0.25 + 0.5 * (i * 0.7320508 % 1)), (x, y), 0.6 + i % 3 * 0.35)
        for depth, (tall, slow, shade) in enumerate(((0.17, 0.10, 0.10), (0.09, 0.22, 0.30))):
            shift, wide = self.camera[0] * slow * 170 - r.centerx, 74 - 20 * depth
            first, last = math.floor((r.x + shift) / wide), math.ceil((r.right + shift) / wide)
            points = [(first * wide - shift, r.bottom)]
            for k in range(first, last + 1):        # ridges and valleys take turns, no two alike
                rise = (0.55 if k % 2 else 0.05) + 0.45 * ((k + 40 * depth) * 0.6180339 % 1)
                points.append((k * wide - shift, base - tall * r.height * rise))
            points.append((last * wide - shift, r.bottom))
            c.polygon(mix(look.low, look.ground, shade), points)

    def _draw_world(self, c: Canvas, r: Rect, screen, left: float, right: float,
                    top: float, plain: bool, instruments: bool) -> None:
        trial, look = self.trials[0], self.look
        every = 1 if self.scale > 60 else 2
        metres = [m for m in range(math.ceil(left), math.floor(right) + 1) if m % every == 0]
        roof = mix(look.ground, BACKGROUND, 0.45)
        for rock, color, beyond in ((trial.scenario.terrain.sections, look.ground, r.bottom + 2),
                                    (trial.scenario.terrain.roof, roof, r.y - 2)):
            for surface in self._surfaces(rock, left, right):
                line = [screen(p) for p in surface]
                line[0], line[-1] = (max(line[0][0], r.x - 50), line[0][1]), (min(line[-1][0], r.right + 50), line[-1][1])
                c.polygon(color, [*line, (line[-1][0], beyond), (line[0][0], beyond)])
                c.lines(look.edge, line, 2)
        if not plain:
            for metre in metres:                    # posts in the ground, to judge speed and distance by
                x, y = screen((metre, trial.scenario.terrain.height(metre)))
                c.line(mix(look.ground, INK, 0.35), (x, y + 4), (x, y + 16), 2)
                c.text(f"{metre} m", (x, r.bottom - 24), color=MUTED, align="center")
        goal = trial.start_x + trial.challenge.target
        if trial.challenge.vertical:                # how high its lowest part has been
            height = 0.0 if trial.settling else trial.displacement()
            if height >= 0.01 and not plain:
                x0, y = screen((left, height))
                for x in range(int(x0), r.right, 14):
                    c.line(mix(look.low, INK, 0.45), (x, y), (x + 7, y))
                c.text(f"{100 * height:.0f} cm", (r.right - 14, y - 24), "bold", align="right")
        elif left < goal < right:
            sx, sy = screen((goal, trial.scenario.terrain.height(goal)))
            pole = max(top + 4, sy - min(130, 0.5 * r.height))
            c.line(GOOD, (sx, sy), (sx, pole), 2)
            c.polygon(GOOD, [(sx, pole), (sx + 30, pole + 9), (sx, pole + 18)])
            if not plain:
                c.text("goal", (sx + 34, pole), color=INK)
        if left < trial.start_x < right and instruments:
            sx, sy = screen((trial.start_x, trial.scenario.terrain.height(trial.start_x)))
            c.line(mix(look.low, INK, 0.4), (sx, sy), (sx, sy - 54), 2)
            c.text("start", (sx + 6, sy - 58), color=INK)

    @staticmethod
    def _surfaces(sections, left: float, right: float) -> list[list[tuple[float, float]]]:
        """The visible sections as few long lines, broken only where there is a gap or a step."""
        out: list[list[tuple[float, float]]] = []
        for s in sections:
            if s.x1 < left or s.x0 > right:
                continue
            if not out or out[-1][-1] != (s.x0, s.y0):
                out.append([(s.x0, s.y0)])
            out[-1].append((s.x1, s.y1))
        return out

    def _draw_organism(self, c: Canvas, screen, trial: Trial, trail, faded: bool, plain: bool,
                       instruments: bool) -> None:
        """Silver bars with rounded ends. The first body lies in front, and a thin gap parts what overlaps."""
        fade, sky = 0.7 if faded else 0.0, self.look.low
        gap = mix(self.look.high, sky, 0.35)
        if self.show_trail and len(trail) > 1 and not plain:
            c.lines(mix(GOOD, sky, 0.35 + fade / 2), [screen(p) for p in trail], 1)
        pins: dict[int, list] = {}
        for link in trial.phenotype.links:
            pins.setdefault(link.parent, []).append(link)
        for i in reversed(range(len(trial.bodies))):
            body, part = trial.bodies[i], trial.phenotype.parts[i]
            color, half, thick = MATERIAL_COLORS[part.gene.material], part.gene.length / 2, part.gene.width / 2
            if self.show_collision:             # the true shape, corners and all
                points = [screen(body.local_to_world(p)) for p in
                          ((-half, -thick), (half, -thick), (half, thick), (-half, thick))]
                c.lines(mix(color, sky, fade), [*points, points[0]], 1.5)
                continue
            if not faded:
                c.polygon(gap, self._bar(screen, body, half, thick, 1.5 / self.scale))
            c.polygon(mix(color, sky, fade), self._bar(screen, body, half, thick))
            if faded:
                continue
            if i == 0 and self.cfg.body.load:   # what it has to carry, fixed to the first body
                k = 0.022 * (1 + min(3.0, self.cfg.body.load) / 3)
                c.polygon(INK, self._bar(screen, body, k, k, 1.2 / self.scale, 0.3))
                c.polygon(gap, self._bar(screen, body, k, k, 0.0, 0.3))
            if not instruments:
                for link in pins.get(i, ()):
                    self._draw_pin(c, screen, trial, link, gap)
        if faded:
            return
        if instruments or self.show_collision:
            for link in trial.phenotype.links:
                self._draw_pin(c, screen, trial, link, gap)
        if self.show_forces:
            joint = {id(trial.bodies[k.child]): k for k in trial.phenotype.links}
            for m in trial.motors:
                if abs(m.torque) > 1e-3:
                    x, y = screen(m.b.local_to_world(joint[id(m.b)].child_local))
                    size = 14 + 24 * abs(m.torque) / self.cfg.body.max_torque
                    start = 0 if m.torque > 0 else math.pi
                    c.arc(INK, Rect(x - size, y - size, 2 * size, 2 * size), start, start + 2.4)
        if plain:
            return
        self._draw_senses(c, screen, trial)
        if instruments:
            x, y = screen(trial.com())
            c.circle(BACKGROUND, (x, y), 6)
            c.circle(INK, (x, y), 5, 1)
            c.line(INK, (x - 8, y), (x + 8, y))
            c.line(INK, (x, y - 8), (x, y + 8))

    @staticmethod
    def _bar(screen, body, half: float, thick: float, grow: float = 0.0,
             roundness: float = 0.45) -> list[tuple[float, float]]:
        """The outline of a bar with rounded ends, `grow` metres larger on every side."""
        half, thick = max(1e-3, half + grow), max(1e-3, thick + grow)
        r = roundness * min(half, thick)
        (x, y), c, s = body.position, math.cos(body.angle), math.sin(body.angle)
        points = []
        for u, v in ROUND:
            u, v = math.copysign(half - r, u) + r * u, math.copysign(thick - r, v) + r * v
            points.append(screen((x + c * u - s * v, y + s * u + c * v)))
        return points

    def _draw_pin(self, c: Canvas, screen, trial: Trial, link, gap) -> None:
        """A joint: an orange dot where a motor drives it, a dark hole where it swings freely."""
        p = screen(trial.bodies[link.child].local_to_world(link.child_local))
        bar = min(trial.phenotype.parts[i].gene.width for i in (link.parent, link.child))
        radius = max(1.8, min(5.0, 0.3 * bar * self.scale))
        c.circle(gap, p, radius + 1)
        if link.gene.motor:
            c.circle(ACCENT, p, radius)

    @staticmethod
    def _draw_senses(c: Canvas, screen, trial: Trial) -> None:
        """A square per sensor, filled brighter the stronger it reads. Range beams end at the hit."""
        crowd: dict[tuple[int, int], int] = {}
        for sense in trial.senses:
            strength = min(1.0, abs(sense.reading))
            color = mix(BACKGROUND, SENSE, 0.35 + 0.65 * strength)
            place = sense.place()
            if sense.gene.kind == "range":
                start, end = sense.beam()
                hit = tuple(a + (b - a) * (1 - sense.reading) for a, b in zip(start, end))
                c.line(color, screen(start), screen(hit))
                if sense.reading > 0:
                    c.circle(color, screen(hit), 3)
            x, y = screen(place)
            slot = (round(x), round(y))         # sensors at the same spot sit side by side
            x += 11 * crowd.setdefault(slot, 0)
            crowd[slot] += 1
            box = Rect(0, 0, 11, 11)
            box.center = (x, y - 14 if sense.gene.kind != "range" else y)
            c.fill(SENSE, box, 2)
            c.fill(color, box.inflate(-2, -2), 1)
