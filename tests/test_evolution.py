from dataclasses import replace

import numpy as np
import pytest
from helpers import make_trial, small_config, valid_genome

from mechgenesis.core.config import ExperimentConfig
from mechgenesis.core.randomness import stream
from mechgenesis.evolution.engine import Evolution
from mechgenesis.evolution import evaluation
from mechgenesis.evolution.evaluation import Evaluator, evaluate
from mechgenesis.evolution.fitness import error_vector, fitness, objective
from mechgenesis.evolution.selection import SELECTORS
from mechgenesis.physics.world import TrialResult
from mechgenesis.storage import checkpoints

BASE = TrialResult(True, "time limit", False, 0.5, 5.0, 50.0, 30.0, 30.0, 2.0, 4, 2, 1.0, 0.0)


def fingerprint(evo):
    skip = ("seconds", "evaluations_per_second")
    return ([{k: v for k, v in h.items() if k not in skip} for h in evo.history],
            [(i.id, i.fitness, i.genome.to_dict()) for i in evo.population],
            evo.champions, evo.extinctions, evo.lineage.to_list())


def test_fitness_is_feasibility_first():
    cfg = ExperimentConfig()
    invalid = replace(BASE, valid=False, progress=0.0)
    still = replace(BASE, progress=0.0, energy_used=0.1, mass=0.1, components=2)
    moved = replace(BASE, progress=0.05, energy_used=100, mass=5, components=12)
    solved = replace(BASE, success=True, progress=1.0, energy_used=100, mass=5, components=12)
    thrifty = replace(solved, energy_used=40)
    scores = [fitness(r, cfg) for r in (invalid, still, moved, solved, thrifty)]
    assert scores == sorted(scores) and len(set(scores)) == 5


def test_objective_uses_configured_weights():
    cfg = ExperimentConfig()
    e = error_vector(BASE, cfg)
    assert e == {"task": 0.5, "energy": 0.5, "mass": 0.4, "time": 1.0,
                 "complexity": pytest.approx(4 / 12), "robustness": 0.0}
    assert objective(e, cfg) == pytest.approx((0.3 + 0.075 + 0.1) / 0.85)
    cfg.fitness.mass, cfg.fitness.complexity = 0.1, 0.05        # as in evolutions from before 2026-12-25
    assert objective(e, cfg) == pytest.approx(0.3 + 0.075 + 0.04 + 0.1 + 0.05 * 4 / 12)


def test_the_score_never_judges_the_body():
    """Two machines that do the same must score the same, whatever they weigh and however many parts they have."""
    cfg = ExperimentConfig()
    for r in (BASE, replace(BASE, success=True, progress=1.0)):
        assert fitness(r, cfg) == fitness(replace(r, mass=4.9, components=12), cfg)


@pytest.mark.parametrize("name", list(SELECTORS))
def test_selection_favours_but_does_not_guarantee_the_best(name):
    cfg = small_config().evolution
    fit, rng = np.linspace(0, 1, 20), stream(1, "sel")
    picks = np.array([SELECTORS[name](fit, rng, cfg) for _ in range(4000)])
    assert fit[picks].mean() > 0.6
    assert len(set(picks)) > 15


def test_runs_are_reproducible_and_seeds_differ():
    def go(seed):
        cfg = small_config()
        cfg.seed = seed
        evo = Evolution(cfg)
        evo.run(3)
        return fingerprint(evo)
    assert go(1) == go(1)
    assert go(1) != go(2)


def test_parallel_evaluation_changes_nothing():
    a = Evolution(small_config())
    a.run(3)
    with Evaluator(3) as pool:
        b = Evolution(small_config(), pool)
        b.run(3)
    assert fingerprint(a) == fingerprint(b)


def test_no_trial_runs_in_the_program_itself(monkeypatch):
    """Not even a single one that is left over: the window froze whenever it had to wait for it."""
    genome, cfg = valid_genome(1), small_config()
    with Evaluator(2) as pool:
        monkeypatch.setattr(evaluation, "run_trials", None)           # the workers have their own copy
        ran = pool([genome], cfg)
    monkeypatch.undo()
    assert ran == Evaluator(1)([genome], cfg)


def test_checkpoint_resume_equals_uninterrupted_run(tmp_path):
    whole = Evolution(small_config())
    whole.run(5)
    first = Evolution(small_config())
    first.run(2)
    resumed = checkpoints.load(checkpoints.save(first, tmp_path / "c.json.gz"))
    assert fingerprint(resumed) == fingerprint(first)
    resumed.run(3)
    assert fingerprint(resumed) == fingerprint(whole)


def test_bold_then_fine_depends_on_the_generation_only():
    e = ExperimentConfig().evolution
    assert [(g, e.at(g).mutation_mean, e.at(g).mutation_scale) for g in (1, 19, 20, 500)] == [
        (1, 4.0, 2.0), (19, 4.0, 2.0), (20, 2.0, 1.0), (500, 2.0, 1.0)]
    assert (e.mutation_mean, e.mutation_scale) == (4.0, 2.0)        # what the person chose stays
    e.fine_from = 0
    assert e.at(500) is e                                           # never
    with pytest.raises(ValueError):
        small_config(fine_from=-1).validate()


def test_bold_then_fine_changes_nothing_before_it_begins_and_survives_a_save(tmp_path):
    bold, fine = (Evolution(small_config(mutation_mean=6.0, fine_from=g)) for g in (0, 4))
    bold.run(3)
    fine.run(3)
    assert fingerprint(bold) == fingerprint(fine)
    resumed = checkpoints.load(checkpoints.save(fine, tmp_path / "c.json.gz"))
    for evo in (bold, fine, resumed):
        evo.run(6)
    assert fingerprint(fine) == fingerprint(resumed) != fingerprint(bold)

    def changes(evo):
        return sum(len(r.mutations) for r in evo.lineage.records.values() if r.born >= 4)
    assert changes(fine) < 0.7 * changes(bold)


def test_inheritance_and_lineage():
    evo = Evolution(small_config(mutation_mean=0))
    evo.run(3)
    for i in evo.population:
        chain = evo.lineage.ancestry(i.id)
        assert chain[-1].born == 0 and chain[-1].id == chain[0].founder
        assert all(r.genome == i.genome for r in chain)      # no mutation: exact inheritance


def test_elites_survive_and_best_never_drops():
    evo = Evolution(small_config(elite_fraction=0.2))
    evo.run(5)
    best = [h["best_fitness"] for h in evo.history]
    assert best == sorted(best)
    assert evo.evaluations == 10 + 4 * 8


def test_extinct_founders_have_no_living_descendants():
    evo = Evolution(small_config())
    evo.run(6)
    living = {evo.lineage.records[i.id].founder for i in evo.population}
    dead = [f for _, f in evo.extinctions]
    assert len(dead) == len(set(dead)) and not living & set(dead)
    assert len(living) + len(dead) == 10


def test_random_search_has_equal_budget_and_no_inheritance():
    a, b = Evolution(small_config(mode="random")), Evolution(small_config())
    a.run(4), b.run(4)
    assert a.evaluations == b.evaluations
    assert all(not r.parents for r in a.lineage.records.values())


def test_frame_by_frame_stepping_equals_headless():
    """What the renderer does (reading state between bursts of steps) changes nothing."""
    cfg, g = small_config(), valid_genome(7)
    trial, burst = make_trial(g, cfg), 0
    while not trial.done:
        burst = burst % 7 + 1
        for _ in range(burst):
            trial.step()
        trial.com(), trial.mechanical_energy(), [b.position for b in trial.bodies]
    assert trial.result() == evaluate(g, cfg).main


def test_multiple_environments():
    cfg = small_config()
    cfg.challenge.environments = 3
    e = evaluate(valid_genome(7), cfg)
    assert len(e.trials) == 3 and e.spread >= 0


def test_config_round_trip_and_rejects_bad_settings():
    cfg = small_config()
    assert ExperimentConfig.from_dict(cfg.to_dict()) == cfg
    with pytest.raises(ValueError):
        ExperimentConfig.from_dict({"evolution": {"populaton": 5}})
    with pytest.raises(ValueError):
        ExperimentConfig.from_dict({"evolution": {"population": 1}})
    for name in ("../../elsewhere", "C:\\x", "a/b", ""):
        with pytest.raises(ValueError):
            ExperimentConfig(name=name)
