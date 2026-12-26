"""Every screen at many sizes: nothing overlaps, is cut short or cannot be reached."""
import pygame
import pytest
from gui import buttons_of, click, idle, launch, open_example, wait
from helpers import small_config

from mechgenesis.core.worlds import enter
from mechgenesis.evolution.engine import Evolution
from mechgenesis.storage import checkpoints
from mechgenesis.storage.library import EXAMPLES
from mechgenesis.visualization.app import SMALLEST
from mechgenesis.visualization.inspector import TABS
from mechgenesis.visualization.widgets import Canvas

SIZES = [(700, 600), (768, 780), (768, 1000), (999, 640), (1000, 600), (1024, 680), (1169, 700),
         (1170, 700), (1260, 680), (1480, 900), (1912, 1037)]


@pytest.fixture(scope="module")
def evolved(tmp_path_factory, examples):
    """A short sensing run with large bodies, so that every panel has a lot to show."""
    cfg = small_config()
    cfg.challenge.name = "obstacles"
    cfg.body.sensors, cfg.body.initial_reflexes = True, (3, 6)
    cfg.body.initial_bodies = (7, 12)
    a = launch(tmp_path_factory.mktemp("runs"), examples, cfg)
    for g in range(3):
        a.lab.step()
        wait(a, lambda: a.lab.evo.generation == g and not a.lab.busy)
    a.lab.evo.history[-1]["evaluations"] = 1_234_567
    a.lab.save()
    idle(a)
    a.library.refresh()
    a.library.wait()
    yield a
    a.close()


def layout_faults(app, monkeypatch) -> set[str]:
    """Draw one frame. Report text that overlaps other text, is cut short or leaves the window."""
    drawn, original = [], Canvas.text

    def record(self, s, pos, font="small", color=None, align="left", width=None):
        wanted = self.width(s, font)
        r = original(self, s, pos, font, color or (255, 255, 255), align, width)
        clip, whole = self.surface.get_clip(), self.surface.get_rect()
        seen = r.clip(pygame.Rect(*(v / self.scale for v in clip)))
        if seen.width > 2 and seen.height > 8:
            drawn.append((s, seen.inflate(-2, -8)))
        if clip == whole and r.width < wanted - 2 and not free_text(app, s):
            faults.add(f"cut short: {s}")
        if clip == whole and (r.x < 0 or r.right > self.size[0]):
            faults.add(f"outside the window: {s}")
        return r
    faults: set[str] = set()
    with monkeypatch.context() as m:
        m.setattr(Canvas, "text", record)
        app.frame(0.01)
    for i, (s, a) in enumerate(drawn):
        for t, b in drawn[i + 1:]:
            if a.colliderect(b):
                faults.add(f"overlap: {s!r} and {t!r}")
    return faults


def free_text(app, s: str) -> bool:
    """Messages and names of any length may end in an ellipsis."""
    return s.startswith(("Loaded", "Saved", "Generation", "Best of generation", "Lab: ", app.title))


def resize(app, size):
    k = app.canvas.scale
    app.window.size = round(size[0] * k), round(size[1] * k)
    app.frame(0.01)
    assert app.canvas.size == size


@pytest.mark.parametrize("size", SIZES)
def test_nothing_overlaps_in_the_laboratory(evolved, size, monkeypatch):
    app, lab, faults = evolved, evolved.laboratory, set()
    app.screen = lab
    resize(app, size)
    leader = app.lab.evo.population[0].id

    def look(where):
        for fault in layout_faults(app, monkeypatch):
            faults.add(f"{where}: {fault}")
    for ind in app.lab.evo.population[:3]:
        app.select(ind.id)
        for side in ("Controls", "Inspector"):
            lab.side = side
            for tab in TABS if lab._shows("Inspector") else TABS[:1]:
                lab.inspector._open(tab)
                look(f"{side} {tab}")
                lab.inspector.scroll = 10_000
                app.frame(0.01)
                look(f"{side} {tab} scrolled")
    lab._scrub(lab.timeline.x + 5)
    look("timeline")
    app.show_swarm()
    look("swarm")
    app.select(leader)
    for x in range(lab.strip.x, size[0], 97):                   # hover readouts
        for y in (lab.strip.centery, size[1] - 60):
            with monkeypatch.context() as m:
                m.setattr(pygame.mouse, "get_pos", lambda: (x, y))
                look("hover")
    assert not faults, "\n".join(sorted(faults))


@pytest.mark.parametrize("size", SIZES)
def test_nothing_overlaps_in_the_simple_screens(evolved, size, monkeypatch):
    app, explore, faults = evolved, evolved.explore, set()

    def look(where):
        for fault in layout_faults(app, monkeypatch):
            faults.add(f"{where}: {fault}")
        shown = [b for b in buttons_of(app.screen) if b.rect.width]
        for i, b in enumerate(shown):
            if not app.canvas.surface.get_rect().contains(b.rect) and app.screen is explore:
                faults.add(f"{where}: button {b.text or b.icon} leaves the window")
            for other in shown[i + 1:]:
                if b.rect.colliderect(other.rect):
                    faults.add(f"{where}: buttons {b.text!r} and {other.text!r} overlap")
    app.screen = explore
    resize(app, size)
    for ind in (*app.lab.evo.population[:3], app.lab.evo.population[-1]):
        app.select(ind.id)
        for moment in range(3):                                  # settling, moving, finished
            look(f"explore {ind.id}")
            while moment and not app.viewer.leader.done:
                app.viewer.leader.step()
    for g in range(3):
        app.select_generation(g)
        look(f"generation {g}")
    explore._toggle_tour()
    look("tour")
    explore.stop_tour()
    app.lab.running = True                                       # only the wording is checked
    look("running")
    app.lab.running = False
    for x in range(explore.plot.x, explore.plot.right, 90):
        with monkeypatch.context() as m:
            m.setattr(pygame.mouse, "get_pos", lambda: (x, explore.plot.centery))
            look("hover timeline")
    for x in range(explore.strip.x, explore.strip.right, 40):
        with monkeypatch.context() as m:
            m.setattr(pygame.mouse, "get_pos", lambda: (x, explore.strip.centery))
            look("hover population")
    app.show_best()
    for screen in (app.home, app.create):
        app.screen, screen.scroll = screen, 0
        for _ in range(8):
            look(type(screen).__name__)
            screen.scroll = min(screen.hidden, screen.scroll + 150)
    app.create.luck = 999
    look("create")
    app.say("This is now your own copy, \"Heavy obstacle course on rubber 12\". The original stays as it was.")
    app.screen = app.laboratory
    app.message_left = 0
    assert not faults, "\n".join(sorted(faults))


@pytest.mark.parametrize("size", [(700, 600), (1260, 680)])
def test_every_control_can_be_reached_in_a_small_window(evolved, size):
    app, lab = evolved, evolved.laboratory
    app.screen, lab.side, lab.settings_scroll = lab, "Controls", 0
    resize(app, size)
    seen, controls = set(), [lab.speed, *lab.next_sliders, *lab.new_sliders, *lab.new_buttons]
    for lab.settings_scroll in range(0, lab.settings_hidden + 40, 40):
        app.frame(0.01)
        seen |= {id(x) for x in controls if lab.settings_area.contains(x.rect)}
    assert len(seen) == len(controls)
    for b in (*lab.run_buttons, *lab.view_buttons):
        assert app.window.get_surface().get_rect().contains(b.rect)


def test_a_setting_scrolled_out_of_sight_cannot_be_clicked(evolved):
    app, lab = evolved, evolved.laboratory
    app.screen, lab.side = lab, "Controls"
    resize(app, SMALLEST)
    lab.settings_scroll = 10_000
    app.frame(0.01)
    hidden = [s for s in (lab.speed, *lab.next_sliders) if s.rect.bottom < lab.settings_area.y]
    assert hidden
    before = [s.value for s in hidden]
    for s in hidden:
        click(app, s.rect)
    assert [s.value for s in hidden] == before and not any(s.dragging for s in hidden)


def test_clicking_a_machine_opens_the_inspector_in_a_narrow_window(evolved):
    app, lab = evolved, evolved.laboratory
    app.screen, lab.side = lab, "Controls"
    resize(app, (768, 780))
    click(app, pygame.Rect(lab.strip.x + 2, lab.strip.y, 2, 20))
    assert lab.side == "Inspector" and app.selection.record.id == app.lab.evo.population[0].id
    app.frame(0.01)
    click(app, lab.side_buttons[0].rect)
    assert lab.side == "Controls"


# The tests below open and close windows of their own, which would end the shared one used above.

def test_the_first_page_fits_the_real_examples(tmp_path, monkeypatch):
    evo = Evolution(small_config())
    evo.advance()
    checkpoints.save(evo, tmp_path / "mine-s1" / "checkpoint.json.gz")
    a = launch(tmp_path, EXAMPLES)
    a.library.wait()
    faults = set()
    for size in SIZES:
        resize(a, size)
        width = a.home._cards(a.library.examples)[0].rect.width - 32
        faults |= {f"{size}: {e.title} is cut off" for e in a.library.examples
                   if len(a.canvas.wrap(e.about, width, "note")) > 2}
        for a.home.scroll in range(0, a.home.hidden + 150, 150):
            faults |= {f"{size}: {fault}" for fault in layout_faults(a, monkeypatch)}
    a.close()
    assert not faults, "\n".join(sorted(faults))


@pytest.mark.parametrize("scale", [1.25, 1.5, 2.0])
def test_the_window_works_on_dense_screens(tmp_path, examples, scale, monkeypatch):
    a = launch(tmp_path, examples, scale=scale, size=(1000, 700))
    a.library.wait()
    a.frame(0.01)
    assert a.window.size == (round(1000 * scale), round(700 * scale)) and a.canvas.size == (1000, 700)
    faults = layout_faults(a, monkeypatch)
    open_example(a)                                          # the click lands where the card is drawn
    assert a.screen is a.explore
    faults |= layout_faults(a, monkeypatch)
    assert not faults, "\n".join(sorted(faults))
    a.close()


@pytest.mark.parametrize("world", ["wild", "leap"])
def test_nothing_overlaps_for_machines_with_a_load(tmp_path, examples, world, monkeypatch):
    cfg = small_config()
    enter(cfg, world)
    cfg.body.initial_bodies, cfg.challenge.duration = (12, 18), 2.0
    cfg.body.length = (0.08, 0.30)                  # so many long bars are nearly always invalid
    app, faults = launch(tmp_path, examples, cfg), set()
    try:
        app.lab.step()
        wait(app, lambda: app.lab.evo.generation == 0 and not app.lab.busy)
        app.screen = app.explore
        wait(app, lambda: app.viewer.habits)
        habits = app.viewer.habits
        habits.jumps, habits.highest = 23, 0.31                  # as much text as there can be
        for size in SIZES:
            resize(app, size)
            for screen in (app.explore, app.laboratory):
                app.screen = screen
                faults |= {f"{size}: {fault}" for fault in layout_faults(app, monkeypatch)}
        app.screen = app.explore
        names = [name for name, _ in app.explore.facts()[3]]
        assert "Feet" in names and "Jumps" in names
        assert app.explore.scale() < cfg.challenge.target_distance
    finally:
        app.close()
    assert not faults, "\n".join(sorted(faults))
