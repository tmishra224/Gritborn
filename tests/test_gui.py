"""Whole sessions in the window, as a person would have them."""
import itertools
from pathlib import Path

import pygame
import pytest
from gui import button, click, idle, key, launch, open_example, press, wait
from helpers import small_config

from mechgenesis import NAME, TAGLINE
from mechgenesis.core.config import CHALLENGES, ExperimentConfig
from mechgenesis.evolution.engine import Evolution
from mechgenesis.storage import checkpoints
from mechgenesis.storage.library import EXAMPLES
from mechgenesis.visualization import home as home_screen, renderer
from mechgenesis.visualization.inspector import TABS
from mechgenesis.visualization.widgets import Canvas


# -- the laboratory ---------------------------------------------------------------------------------

def test_full_session(app):
    lab = app.laboratory
    app.frame(0.01)
    assert app.screen is lab
    click(app, lab.run_buttons[1].rect)                       # one generation
    wait(app, lambda: app.lab.evo.generation == 0 and app.viewer.trials)
    assert app.selection.record.id == app.lab.evo.champions[0]

    click(app, lab.run_buttons[0].rect)                       # run, then pause
    wait(app, lambda: app.lab.evo.generation >= 3)
    click(app, lab.run_buttons[0].rect)
    idle(app)

    worst = app.lab.evo.population[-1]
    app.frame(0.01)
    click(app, pygame.Rect(lab.strip.right - 3, lab.strip.y, 2, 20))
    assert app.selection.record.id == worst.id
    for tab in TABS:
        click(app, button(lab.inspector.buttons, tab).rect)
        app.frame(0.01)

    click(app, pygame.Rect(lab.timeline.x, lab.timeline.y, 2, 10))
    assert app.selected_generation == 0
    assert app.selection.record.id == app.lab.evo.champions[0]
    click(app, button(lab.view_buttons, "Top 10").rect)
    app.frame(0.05)
    assert len(app.viewer.trials) == 10
    assert app.selected_generation is None
    assert app.selection.record.id == app.lab.evo.champions[-1]


def test_settings_apply_next_generation_and_reevaluate(app):
    app.lab.step()
    wait(app, lambda: app.lab.evo.generation == 0)
    app.frame(0.01)
    slider = next(s for s in app.laboratory.next_sliders if s.label == "Gravity")
    click(app, pygame.Rect(slider.rect.right - 1, slider.rect.y, 2, 20))
    assert app.lab.evo.cfg.physics.gravity == 9.81            # not yet
    before = app.lab.evo.evaluations
    app.lab.step()
    wait(app, lambda: app.lab.evo.generation == 1)
    assert app.lab.evo.cfg.physics.gravity == 20
    assert app.lab.evo.evaluations == before + 10             # elites were retested


def test_a_setting_put_back_is_no_longer_queued(app):
    """Gravity moves in steps of 0.1 from 1, which never meet 9.81, so the slider has to catch there."""
    app.frame(0.01)
    lab, slider = app.lab, next(s for s in app.laboratory.next_sliders if s.label == "Gravity")
    y, home = slider.rect.y + 10, slider._x(9.81)

    def drag(*xs):
        kinds = [pygame.MOUSEBUTTONDOWN] + [pygame.MOUSEMOTION] * (len(xs) - 1)
        for kind, x in zip(kinds, xs):
            app.handle(pygame.event.Event(kind, button=1, pos=(x, y), rel=(0, 0)))
        app.handle(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=(xs[-1], y)))
    drag(home + 2)                                          # taking hold of the knob changes nothing
    assert slider.value == 9.81 and not lab.pending
    drag(home, slider._x(15))
    assert lab.pending == {("physics", "gravity"): 15.0}
    drag(slider._x(15), home + 3)                           # close is enough
    assert slider.value == 9.81 and not lab.pending
    drag(home, home + 1.2)                                  # and yet a small change is possible
    assert 9.81 < slider.value <= 10 and lab.pending
    drag(slider._x(slider.value), slider.rect.x)
    drag(slider.rect.x, home)
    lab.set("evolution", "tournament_size", 7)
    lab.set("evolution", "tournament_size", lab.evo.cfg.evolution.tournament_size)
    assert not lab.pending


def test_the_lab_says_when_mutations_are_halved(app):
    """The two sliders keep the full values, so without this they would seem to lie from generation 20 on."""
    lab, slider = app.lab, app.laboratory.halving
    app.frame(0.01)
    assert (slider.label, slider.value) == ("Halve both from generation", 20)
    click(app, pygame.Rect(slider.rect.x - 1, slider.rect.y, 2, 20))
    assert lab.pending == {("evolution", "fine_from"): 0}           # never
    lab.pending.clear()
    lab.evo.cfg.evolution.fine_from = slider.value = 1
    for g in (0, 1):
        lab.step()
        wait(app, lambda: lab.evo.generation == g)
    app.frame(0.01)
    assert slider.label == "Both halved since generation"
    click(app, pygame.Rect(slider.rect.right - 1, slider.rect.y, 2, 20))
    app.frame(0.01)
    assert lab.pending == {("evolution", "fine_from"): 100} and slider.label == "Halve both from generation"


def test_the_battery_drains_with_the_replay(visitor):
    app = visitor
    open_example(app)
    seen = []
    for _ in range(40):
        app.frame(1 / 30)
        if not app.viewer.leader.done:
            seen.append(app.explore.battery_used())
    used, whole = zip(*seen)
    assert used[0] < used[-1] <= whole[0] and len(set(whole)) == 1
    app.viewer.leader.run()
    assert app.explore.battery_used() == (whole[0], whole[0])


def test_restart_uses_the_chosen_settings_and_todays_checks(app, tmp_path):
    evo = Evolution(small_config())
    evo.cfg.challenge.name = "obstacles"
    evo.cfg.challenge.starts, evo.cfg.challenge.proof_starts = 1, 0        # as an old save would have
    evo.cfg.evolution.lean = False
    evo.cfg.fitness.mass, evo.cfg.fitness.complexity = 0.1, 0.05
    evo.advance()
    path = checkpoints.save(evo, tmp_path / "old-s1" / "checkpoint.json.gz")
    app.lab.load(path)
    idle(app)
    app.frame(0.01)
    app.laboratory.draft.seed = 5
    press(app, "Diversity: none")
    press(app, "Restart with these settings")
    wait(app, lambda: app.lab.evo.cfg.seed == 5 and app.lab.evo.generation == -1)
    cfg = app.lab.evo.cfg
    assert cfg.evolution.diversity != "none"
    assert (cfg.challenge.starts, cfg.challenge.proof_starts, cfg.evolution.lean) == (5, 20, True)
    assert cfg.fitness == ExperimentConfig().fitness            # weight and parts no longer count


def test_a_sensing_experiment_can_be_started_and_inspected(app):
    app.frame(0.01)
    press(app, "Sensors: off")
    app.laboratory.draft.body.initial_reflexes = (6, 8)
    app.laboratory.draft.body.motor_probability = 1.0
    press(app, "Restart with these settings")
    wait(app, lambda: not app.lab.busy and app.lab.evo.cfg.body.sensors)
    app.lab.step()
    wait(app, lambda: app.lab.evo.generation == 0 and app.viewer.trials)
    kinds = set()
    for ind in app.lab.evo.population:
        app.select(ind.id)
        for tab in ("Overview", "Genome"):
            app.laboratory.inspector._open(tab)
            for _ in range(20):
                app.frame(0.1)
        kinds |= {s.gene.kind for s in app.viewer.leader.senses}
    assert len(kinds) >= 5                    # each kind has its own way of being drawn


# -- the simple screens -------------------------------------------------------------------------------

def test_a_first_visit(visitor):
    app, explore = visitor, visitor.explore
    assert app.screen is app.home and len(app.library.examples) == 2
    open_example(app)
    assert app.screen is explore and app.title == "Example 0" and app.lab.example
    evo = app.lab.evo
    assert app.selection.record.id == evo.champions[-1]
    click(app, pygame.Rect(explore.plot.x, explore.plot.y, 2, 10))       # to the beginning
    assert app.selected_generation == 0 and app.selection.record.id == evo.champions[0]
    app.frame(0.01)
    click(app, explore.next.rect)                                        # on to the next winner
    assert app.selected_generation == explore._winners()[1]
    app.frame(0.01)
    click(app, pygame.Rect(explore.strip.right - 2, explore.strip.y, 2, 20))
    assert app.selection.record.id == evo.population[-1].id
    app.frame(0.01)
    if app.selection.record.parents:
        parent = app.selection.record.parents[0]
        click(app, explore.parent.rect)
        assert app.selection.record.id == parent
        app.frame(0.01)
    click(app, explore.best.rect)
    assert app.selection.record.id == evo.champions[-1]
    click(app, explore.lab.rect)
    assert app.screen is app.laboratory
    app.frame(0.01)
    key(app, pygame.K_ESCAPE)
    assert app.screen is explore
    key(app, pygame.K_ESCAPE)
    assert app.screen is app.home


def test_the_tour_goes_from_the_first_machine_to_the_newest(visitor):
    app = visitor
    open_example(app)
    app.frame(0.01)
    click(app, app.explore.watch.rect)
    seen, stops = [app.selected_generation], list(app.explore.tour)
    assert stops[0] == 0 and stops == sorted(set(stops))
    for _ in range(4000):
        app.frame(0.05)
        if app.selected_generation != seen[-1]:
            seen.append(app.selected_generation)
        if not app.explore.tour:
            break
    assert seen == stops and stops[-1] == app.explore._winners()[-1]
    assert app.viewer.speed == 1


def test_the_tour_can_start_and_go_on_from_the_middle(visitor):
    app, explore = visitor, visitor.explore
    open_example(app)
    app.frame(0.01)
    newest = explore._winners()[-1]
    click(app, explore.carry_on.rect)                       # the newest is on show, so nothing lies ahead
    assert newest > 1 and not explore.tour
    app.select_generation(1)
    app.frame(0.01)
    click(app, explore.carry_on.rect)
    assert explore.tour[0] == 1 and explore.tour[-1] == newest and app.selected_generation == 1

    def play(until):
        for _ in range(4000):
            app.frame(0.05)
            if until():
                return
    play(lambda: app.selected_generation != 1)
    now = app.selected_generation
    click(app, explore.carry_on.rect)                       # pause stays where it is
    assert now > 1 and not explore.tour and app.selected_generation == now
    if now < newest:
        click(app, explore.carry_on.rect)
        assert explore.tour[0] == now
        play(lambda: not explore.tour)
    assert app.generation == newest and not explore.tour
    click(app, explore.watch.rect)                          # and this one always starts over
    assert explore.tour[0] == 0


def test_every_choice_when_making_your_own_is_a_valid_world(visitor):
    app, create, names = visitor, visitor.create, set()
    app.base = ExperimentConfig()
    for i, j, k in itertools.product(range(len(home_screen.GROUNDS)), range(len(home_screen.GRAVITIES)),
                                     range(len(home_screen.GRIPS))):
        create.ground, create.gravity, create.grip = i, j, k
        cfg = create.config()
        cfg.validate()
        names.add(cfg.name)
        assert Evolution(cfg).preview() == Evolution(cfg)._founders()[0].genome
    assert len(names) == len(CHALLENGES) * 4 * 3


def test_making_your_own(visitor, tmp_path):
    app, create = visitor, visitor.create
    click(app, app.home.new.rect)
    app.frame(0.01)
    moon = next(r for r, name, i in create.choices if name == "gravity" and i == 0)
    click(app, moon)
    app.frame(0.01)
    click(app, create.start.rect)
    wait(app, lambda: app.lab.evo.generation >= 1 and app.viewer.trials)
    assert app.lab.running and app.title == "Flat ground on the Moon, seed 1"
    assert app.lab.evo.cfg.physics.gravity == 1.62
    app.frame(0.01)
    click(app, app.explore.back.rect)                        # leaving pauses and saves by itself
    idle(app)
    app.library.refresh()
    app.library.wait()
    assert [e.title for e in app.library.saved] == ["Flat ground on the Moon, seed 1"]
    assert len(app.library.saved[0].evo.history) == app.lab.evo.generation + 1


def type_in(app, text):
    for digit in text:
        app.handle(pygame.event.Event(pygame.KEYDOWN, key=ord(digit), unicode=digit))


def test_ones_own_evolutions_are_one_click_away(tmp_path):
    """The ready-made ones fill several screens, so there is a short way past them once there is something to see."""
    a = launch(tmp_path, EXAMPLES, size=(1200, 700))
    a.frame(0.01)
    assert not a.home.mine.rect.width
    evo = Evolution(small_config())
    evo.advance()
    checkpoints.save(evo, tmp_path / "mine-s1" / "checkpoint.json.gz")
    a.library.refresh()
    a.library.wait()
    a.frame(0.01)
    card = a.home._cards(a.library.saved)[0]
    assert card.rect.y > 700
    click(a, a.home.mine.rect)
    a.frame(0.01)
    assert 0 < card.rect.y and card.rect.bottom <= 700
    hardships = {e.evo.cfg.challenge.name for e in a.library.examples if e.hardship}
    assert hardships == set(CHALLENGES) - {"locomotion", "obstacles", "plain"}
    a.close()


def test_a_first_start_is_empty(tmp_path, examples, monkeypatch):
    """Someone who has just downloaded the program finds no evolutions of others among their own."""
    runs, said, original = tmp_path / "runs", [], Canvas.text
    monkeypatch.setattr(Canvas, "text", lambda self, s, *a, **k: said.append(s) or original(self, s, *a, **k))
    a = launch(runs, examples)
    a.library.wait()
    a.frame(0.01)
    assert a.library.examples and not a.library.saved and any(s.startswith("None yet") for s in said)
    assert NAME in said and TAGLINE in said and a.window.title == NAME
    a.close()
    assert not runs.exists()                                 # looking around leaves nothing behind
    ignored = (Path(__file__).parent.parent / ".gitignore").read_text().split()
    assert "runs/" in ignored                                # so nobody's own evolutions are published


def test_choosing_a_seed_and_the_number_of_machines(visitor):
    app, create = visitor, visitor.create
    app.go(create)
    app.frame(0.01)
    click(app, create.seed.rect)
    type_in(app, "0x2050")                                   # only digits count, and no number starts with 0
    app.frame(0.01)
    assert create.seed.active and create.luck == 2050 == create.shown[-1]
    key(app, pygame.K_BACKSPACE)
    assert create.luck == 205
    key(app, pygame.K_ESCAPE)                                # ends the typing, not the visit
    assert app.screen is create and not create.seed.active
    click(app, create.seed.rect)
    key(app, pygame.K_RETURN)                                # nothing typed: the old number stays
    assert app.screen is create and create.luck == 205 and not app.lab.running
    type_in(app, "7")
    assert create.luck == 205                                # no longer typing
    app.frame(0.01)
    click(app, next(r for r, name, i in create.choices if name == "crowd" and i == 2))
    app.frame(0.01)
    click(app, create.start.rect)
    wait(app, lambda: app.lab.evo.generation >= 0 and app.viewer.trials)
    cfg = app.lab.evo.cfg
    assert cfg.seed == 205 and app.title == "Flat ground, seed 205"
    assert len(app.lab.evo.population) == cfg.evolution.population == 2 * app.base.evolution.population


def test_the_choices_can_be_taken_to_the_laboratory(visitor):
    app, create = visitor, visitor.create
    app.go(create)
    create.ground, create.gravity, create.luck = 3, 0, 4321
    app.frame(0.01)
    click(app, create.more.rect)
    wait(app, lambda: not app.opening)
    idle(app)
    app.frame(0.01)
    draft = app.laboratory.draft
    assert app.screen is app.laboratory and app.lab.evo.generation == -1
    assert (draft.challenge.name, draft.physics.gravity, draft.seed) == ("canyons", 1.62, 4321)
    app.lab.step()
    wait(app, lambda: app.lab.evo.generation == 0)
    assert app.lab.evo.cfg.seed == 4321


def test_the_simple_view_never_overstates(visitor):
    """A machine that fails some starts, or was tried from too few, is not shown as reaching the goal."""
    app = visitor
    open_example(app, 1)
    s, m = app.selection, app.measured()
    win = type(m)(**{**m.__dict__, "success": True, "progress": 1.0, "displacement": 10.0})
    s.evaluation.trials[:] = [win] * 25
    s.evaluation.complete = s.evaluation.proven = True
    assert app.explore.facts()[:2] == (True, "Reaches the goal")
    s.evaluation.trials[7] = m
    assert app.explore.facts()[:2] == (False, "Reaches it only sometimes")
    assert "24 of 25" in app.explore.facts()[2]
    s.evaluation.trials[:] = [win]
    app.lab.evo.cfg.challenge.proof_starts = 0
    good, headline, note, _ = app.explore.facts()
    assert not good and "too few" in note
    app.lab.evo.history[-1]["best_fitness"] = 1.5
    assert home_screen.outcome(app.lab.evo)[0] is False


def test_the_lab_can_switch_worlds_and_their_rules(app):
    lab, draft = app.laboratory, app.laboratory.draft
    app.go(lab)
    choice = {b.text.split(":")[0]: b for b in lab.new_buttons}
    seen = []
    for _ in CHALLENGES:
        choice["Challenge"].action()
        draft.validate()
        seen.append((draft.challenge.name, draft.body.muscles, draft.body.load > 0))
    assert sorted(name for name, *_ in seen) == sorted(CHALLENGES)
    assert all(muscles == (name not in ("locomotion", "obstacles")) and not loaded for name, muscles, loaded in seen)
    choice["Load"].action()
    choice["Muscles"].action()
    assert draft.body.load == 0.5 and draft.body.muscles


def test_controls_answer_the_mouse(visitor, monkeypatch):
    app = visitor
    open_example(app)
    explore, c = app.explore, app.canvas
    app.frame(0.01)
    fast, hot = explore.speeds[2], (id(explore.speeds[2]), "hot")
    monkeypatch.setattr(app, "mouse", lambda: fast.rect.center)
    app.frame(1 / 60)
    assert 0 < c.glide(hot, 1) < 1 and c.pointing                        # it brightens softly, under a hand
    first = id(explore.pause)
    start = c._levels[first, "x"]
    click(app, fast.rect)
    app.frame(1 / 60)
    end = fast.rect.x - explore.pause.rect.x
    assert app.viewer.speed == 5 and start < c._levels[first, "x"] < end        # the light is on its way
    for _ in range(60):
        app.frame(1 / 60)
    assert c._levels[first, "x"] == end
    monkeypatch.setattr(app, "mouse", lambda: (1, 1))
    app.frame(1 / 60)
    assert not c.pointing


@pytest.mark.parametrize("name", ["explore", "laboratory"])
def test_a_calm_window_draws_only_the_stage_and_looks_the_same(visitor, name):
    """Charts and lists cost more than the machine. Redrawing them for nothing made the animation stutter."""
    open_example(visitor)
    visitor.go(getattr(visitor, name))
    visitor.viewer.playing = False
    screen, drawn = visitor.screen, []
    everything = screen.draw
    screen.draw = lambda *a: (drawn.append(1), everything(*a))
    for _ in range(300):                                      # 5 seconds, so that the camera has come to rest too
        visitor.frame(1 / 60, sparing=True)
    assert 50 < len(drawn) < 100                              # at first always, then ten times a second

    def picture() -> bytes:
        return pygame.image.tobytes(visitor.window.get_surface(), "RGB")
    visitor.draw(whole=False)
    sparing = picture()
    visitor.draw()
    assert picture() == sparing

    drawn.clear()
    visitor.frame(1 / 60, sparing=True, touched=True)         # the person did something, so nothing may lag behind
    visitor.lab.message = "news"
    visitor.frame(1 / 60, sparing=True)
    assert len(drawn) == 2


def test_a_replay_makes_up_for_a_short_pause(visitor, monkeypatch):
    open_example(visitor)
    v = visitor.viewer
    v.replay()
    clock = itertools.count()
    monkeypatch.setattr(renderer.time, "perf_counter", lambda: next(clock))     # every step seems to take a second
    v.update(0.05)
    assert v.trials[0].steps == 1
    monkeypatch.undo()
    v.update(0.0)
    assert v.trials[0].steps == round(0.05 / v.trials[0].dt)
