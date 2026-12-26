"""Nothing a person does may lose or damage an evolution."""
import random
import subprocess
import sys
import time
from pathlib import Path

import pygame
import pytest
from gui import buttons_of, click, digest, idle, key, launch, open_example, wait
from helpers import small_config

from mechgenesis.core.config import ExperimentConfig
from mechgenesis.core.worlds import enter
from mechgenesis.evolution.engine import Evolution
from mechgenesis.evolution.evaluation import run_trials
from mechgenesis.storage import checkpoints
from mechgenesis.storage.library import Library, folder_title, name_of
from mechgenesis.visualization.lab import KEPT


def test_the_evolutions_that_come_with_the_program_are_sound():
    library = Library("no such folder")
    library.wait()
    assert len(library.examples) >= 4 and not library.saved
    assert len({e.title for e in library.examples}) == len(library.examples)
    for e in library.examples:
        assert not e.broken and e.title == e.evo.cfg.name
        assert all(e.evo.champion(g).genome for g in range(len(e.evo.history)))
        trial = run_trials(e.evo.champion(-1).genome, e.evo.cfg, 0, 1)[0]        # it still replays
        assert trial.valid and trial.displacement > 0.5 * e.evo.history[-1]["best_displacement"]


def test_a_ready_made_evolution_is_copied_before_it_changes(visitor, examples, tmp_path):
    app, before = visitor, digest(examples)
    open_example(app)
    n = len(app.lab.evo.history)
    app.lab.save()                                           # nothing to do, and no file appears
    idle(app)
    assert not list(tmp_path.glob("*/*.gz"))
    app.frame(0.01)
    click(app, app.explore.evolve.rect)
    wait(app, lambda: len(app.lab.evo.history) > n + 1)
    assert "own copy" in app.message and not app.lab.example
    key(app, pygame.K_ESCAPE)
    idle(app)
    assert digest(examples) == before
    assert len(checkpoints.load(next(tmp_path.glob("*/checkpoint.json.gz"))).history) > n


def test_experiments_save_themselves_and_never_take_a_used_name(tmp_path, examples):
    names = set()
    for _ in range(3):
        a = launch(tmp_path, examples, small_config())
        a.lab.step()
        wait(a, lambda: a.lab.evo.generation == 0)
        names.add(a.lab.evo.cfg.name)
        a.close()                                            # closing saves
    assert names == {"genesis", "genesis 2", "genesis 3"}
    assert len(list(tmp_path.glob("*/checkpoint.json.gz"))) == 3


def test_continuing_a_save_keeps_the_original_beside_it(app, tmp_path):
    app.lab.step()
    app.lab.save()
    idle(app)
    path = next(tmp_path.glob("*/checkpoint.json.gz"))
    first = path.read_bytes()
    app.lab._written.clear()                                 # as if the program had been restarted
    app.lab.load(path)
    app.lab.step()
    app.lab.save()
    app.lab.step()
    app.lab.save()
    idle(app)
    assert len(checkpoints.load(path).history) == 3
    assert (path.parent / KEPT).read_bytes() == first


def test_no_two_runs_look_alike(tmp_path, examples):
    old = tmp_path / "Caves - ice-s205"                      # named the way it was done until December 2026
    cfg = small_config(population=10)
    enter(cfg, "caves")
    cfg.seed, cfg.physics.friction, cfg.name = 205, 0.1, "Caves - ice"
    evo = Evolution(cfg)
    evo.advance()
    checkpoints.save(evo, old / "checkpoint.json.gz")
    cfg.name = name_of(cfg)
    a = launch(tmp_path, examples, ExperimentConfig())
    for seed in (205, 205, 7):
        cfg.seed = seed
        a.begin(cfg, run=False)
        a.lab.step()
        wait(a, lambda: not a.opening and a.lab.evo.generation == 0)
        a.frame(0.01)
        shown = a.title
        a.lab.save()
        idle(a)
        a.library.refresh()
        a.library.wait()
        assert a.library.saved[0].title == shown             # the newest card is called what the run was called
    assert {e.title for e in a.library.saved} == {"Caves on ice, seed 205", "Caves on ice, seed 205 (2)",
                                                  "Caves on ice, seed 205 (3)", "Caves on ice, seed 7"}
    a.close()
    assert folder_title("obstacles-s1") == "Obstacles, seed 1" and folder_title("robust", 3) == "Robust, seed 3"


def test_every_world_the_lab_can_make_gets_a_usable_name():
    """The names of odd worlds once had a comma, which the program refuses: starting one closed the window."""
    cfg, titles = ExperimentConfig(), set()
    for gravity in [round(1 + 0.1 * i, 4) for i in range(191)] + [1.62, 3.72, 9.81, 20.0]:
        for grip in [round(0.05 * i, 4) for i in range(1, 25)]:
            cfg.physics.gravity, cfg.physics.friction = gravity, grip
            cfg.name = name_of(cfg)
            cfg.validate()
            titles.add(folder_title(f"{cfg.name}-s7"))
            assert folder_title(f"{cfg.name}-s7") == f"{cfg.name}, seed 7"
    assert "Flat ground with grip 0.35 and gravity 7.4, seed 7" in titles
    assert "Flat ground on ice with gravity 7.4, seed 7" in titles


def test_a_long_name_never_hides_the_seed(app):
    canvas, drawn = app.canvas, []
    canvas.text = lambda s, *_, **__: drawn.append(s)
    canvas.name("Heavy obstacle course on rubber, seed 461 (2)", (0, 0), "strong", 220)
    assert drawn[0].startswith("Heavy") and drawn[0].endswith("…, seed 461 (2)")
    assert canvas.width(drawn[0], "strong") <= 220


def test_two_windows_never_write_to_the_same_save(tmp_path, examples):
    windows = [launch(tmp_path, examples, small_config()) for _ in range(2)]
    for a in windows:                                        # both start under the same name
        a.lab.step()
        idle(a)
    names = {a.lab._store().parent.name for a in windows}
    for a in windows:
        a.close()
    assert names == {"genesis-s1", "genesis 2-s1"}


def test_a_save_in_a_renamed_folder_does_not_replace_its_namesake(app, tmp_path):
    app.lab.step()
    app.lab.save()
    idle(app)
    original = next(tmp_path.glob("*/checkpoint.json.gz"))
    before = original.read_bytes()
    other = tmp_path / "robust" / "checkpoint.json.gz"       # as `--out runs/robust` makes
    other.parent.mkdir()
    other.write_bytes(before)
    app.lab._written.clear()
    app.lab.load(other)
    app.lab.step()
    app.lab.save()
    idle(app)
    assert original.read_bytes() == other.read_bytes() == before
    assert len(checkpoints.load(tmp_path / "genesis 2-s1" / "checkpoint.json.gz").history) == 2


def test_a_failed_save_is_reported_and_nothing_is_lost(app, tmp_path, monkeypatch):
    def full(*_):
        raise OSError("No space left on device")
    app.lab.step()
    idle(app)
    app.go(app.explore)
    with monkeypatch.context() as m:
        m.setattr(checkpoints, "save", full)
        app.lab.save()
        while not app.lab.failed:
            time.sleep(0.005)
        app.frame(0.01)
        assert "No space left" in app.message
    app.lab.save()                                           # once there is room again
    idle(app)
    assert len(checkpoints.load(next(tmp_path.glob("*/checkpoint.json.gz"))).history) == 1


def test_copy_leaves_the_original_alone(app, tmp_path):
    app.lab.step()
    app.lab.branch()
    app.lab.step()
    app.lab.save()
    idle(app)
    lengths = {p.parent.name: len(checkpoints.load(p).history) for p in tmp_path.glob("*/checkpoint.json.gz")}
    assert lengths == {"genesis-s1": 1, "genesis 2-s1": 2}


def test_a_damaged_file_harms_nothing(tmp_path, examples):
    (tmp_path / "bad-s1").mkdir()
    (tmp_path / "bad-s1" / "checkpoint.json.gz").write_bytes(b"not a save")
    a = launch(tmp_path, examples)
    a.library.wait()
    a.frame(0.01)
    entry = a.library.saved[0]
    assert entry.broken and not any(e.broken for e in a.library.examples)
    click(a, a.home._cards([entry])[0].rect)
    assert a.screen is a.home
    a.open(entry)                                            # as `--resume` would
    while a.opening:
        a.frame(0.01)
        time.sleep(0.005)
    assert a.screen is a.home and "could not be opened" in a.message
    a.open(a.library.examples[0])
    wait(a, lambda: a.viewer.trials)                         # and the program still works
    a.close()


@pytest.mark.parametrize("seed", range(4))
def test_random_poking_breaks_nothing(tmp_path, examples, seed):
    rng, before = random.Random(seed), digest(examples)
    evo = Evolution(small_config())
    evo.cfg.name = "mine"
    evo.advance()
    checkpoints.save(evo, tmp_path / "mine-s1" / "checkpoint.json.gz")
    a = launch(tmp_path, examples, scale=(1.0, 1.25)[seed % 2])
    a.base = small_config()
    a.library.wait()
    screens, keys = set(), (pygame.K_SPACE, pygame.K_LEFT, pygame.K_RIGHT, pygame.K_n, pygame.K_ESCAPE,
                            pygame.K_RETURN, pygame.K_UP, pygame.K_DOWN)
    for i in range(500):
        w, h = a.window.size
        pos = rng.randrange(w), rng.randrange(h)
        kind = rng.random()
        if kind < 0.55:                                      # half the clicks aim at a real button
            shown = [b for b in buttons_of(a.screen) if b.rect.width]
            if shown and rng.random() < 0.6:
                pos = tuple(v * a.canvas.scale for v in rng.choice(shown).rect.center)
            a.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=pos))
            if rng.random() < 0.4:
                a.handle(pygame.event.Event(pygame.MOUSEMOTION, pos=(pos[0] + 40, pos[1]), rel=(40, 0),
                                            buttons=(1, 0, 0)))
            a.handle(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=pos))
        elif kind < 0.75:
            key(a, rng.choice(keys))
        elif kind < 0.9:
            a.handle(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=rng.choice((-3, -1, 1, 3))))
        elif kind < 0.93:
            k = a.canvas.scale
            a.window.size = round(rng.randint(700, 1600) * k), round(rng.randint(600, 1000) * k)
        a.frame(rng.choice((0.0, 0.016, 0.3)))
        screens.add(type(a.screen).__name__)
        assert a.lab._thread.is_alive() and not a.lab.failed, a.lab.message
    a.close()
    assert len(screens) == 4 and digest(examples) == before
    saves = list(tmp_path.glob("*/checkpoint.json.gz"))
    for path in saves:
        checkpoints.load(path)
    mine = checkpoints.load(tmp_path / "mine-s1" / "checkpoint.json.gz")
    assert mine.lineage.records[1].born == 0 and mine.history[0] == {**evo.history[0]}


def test_replays_can_end_while_evolution_runs_in_another_thread():
    """This once closed the program without warning. Without `_take_apart` it does so within two seconds."""
    done = subprocess.run([sys.executable, str(Path(__file__).with_name("two_threads.py")), "10"],
                          capture_output=True, text=True, timeout=100)
    assert done.returncode == 0 and "replays" in done.stdout, done.stderr[-500:]


def ended(pid: int, seconds: float) -> bool:
    """Whether the process with this id is gone within so many seconds."""
    for _ in range(round(seconds / 0.2)):
        listed = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"] if sys.platform == "win32"
                                else ["ps", "-p", str(pid)], capture_output=True, text=True).stdout
        if str(pid) not in listed:
            return True
        time.sleep(0.2)
    return False


def test_workers_do_not_outlive_a_crash():
    """After a crash 16 of them once stayed behind and kept 13 GB of memory reserved."""
    crash = ("import os, sys; sys.path[:0] = ['.', 'tests']\n"
             "from helpers import small_config, valid_genome\n"
             "from mechgenesis.evolution.evaluation import Evaluator\n"
             "if __name__ == '__main__':\n"
             "    e = Evaluator(2); e([valid_genome(s) for s in range(4)], small_config())\n"
             "    print(*e._pool._processes, flush=True); os._exit(3)\n")
    done = subprocess.run([sys.executable, "-c", crash], capture_output=True, text=True, timeout=100,
                          cwd=Path(__file__).parent.parent)
    workers = [int(pid) for pid in done.stdout.split()[-2:]]
    assert done.returncode == 3 and len(workers) == 2, done.stderr[-500:]
    assert all(ended(pid, 20) for pid in workers)
