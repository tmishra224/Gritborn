from dataclasses import replace

import pytest
from helpers import make_trial, small_config, valid_genome
from test_evolution import BASE, fingerprint

from mechgenesis.challenges.base import make_challenge
from mechgenesis.core.config import ExperimentConfig
from mechgenesis.core.worlds import enter
from mechgenesis.evolution import evaluation
from mechgenesis.evolution.engine import Evolution
from mechgenesis.evolution.evaluation import INVALID, Evaluation, Evaluator, evaluate, reliability
from mechgenesis.storage import checkpoints


def course(**evolution):
    cfg = small_config(**evolution)
    cfg.challenge.name = "obstacles"
    return cfg


def test_starts_are_centred_and_flat_ground_needs_one():
    cfg = course()
    assert make_challenge(cfg).offsets() == pytest.approx([0, -0.05, 0.05, -0.1, 0.1])
    assert make_challenge(small_config()).offsets() == [0]
    cfg.challenge.environments = 2
    assert [s.offset for s in make_challenge(cfg).scenarios()][:3] == pytest.approx([0, 0, -0.05])


def test_offset_moves_the_machine_only():
    cfg, g = course(), valid_genome(1)
    a = make_trial(g, cfg)
    c = make_challenge(cfg)
    b = type(a)(g, cfg, c, c.scenarios([0.07])[0])
    assert b.com()[0] - a.com()[0] == pytest.approx(0.07)
    assert b.com()[1] == pytest.approx(a.com()[1])


def test_finishing_a_quick_test_equals_a_full_test():
    cfg, g = course(), valid_genome(7)
    quick = evaluate(g, cfg, quick=True)
    assert len(quick.trials) == 1 and not quick.complete and not quick.success
    assert evaluate(g, cfg, first=quick) == evaluate(g, cfg)


def test_one_lucky_success_is_not_a_solution(monkeypatch):
    def scripted(*outcomes):
        results = iter(outcomes)
        monkeypatch.setattr(evaluation, "Trial", lambda *a: type(
            "T", (), {"run": lambda self: next(results)})())
        return evaluate(None, course())
    win, fail = replace(BASE, success=True, progress=1.0), replace(BASE, progress=0.8)
    lucky, steady_fail = scripted(win, fail, fail, fail, fail), scripted(*[fail] * 5)
    reliable = scripted(*[win] * 5)
    assert steady_fail.fitness < lucky.fitness < 1 < reliable.fitness
    assert scripted(win, win, win, win, replace(win, valid=False)).fitness == INVALID


def test_every_leader_has_been_tested_from_every_start():
    evo = Evolution(course(tested_fraction=0.3))
    for _ in range(4):
        evo.advance()
        assert all(i.evaluation.complete for i in evo.population[:3] if i.fitness > INVALID)
    assert evo.trials > evo.evaluations
    assert not all(i.evaluation.complete for i in evo.population)


def test_a_lucky_leader_is_replaced():
    """The apparent best fails its retest; the machine that inherits the lead is tested in turn."""
    class Fake(Evaluator):
        def __call__(self, genomes, cfg, firsts=None):
            if firsts is None:
                return [Evaluation(0.9 - 0.05 * g, [BASE], False) for g in genomes]
            return [Evaluation(0.1 if g < 3 else f.fitness, f.trials * 5)
                    for g, f in zip(genomes, firsts)]
    from mechgenesis.evolution.engine import Individual
    evo = Evolution(course(tested_fraction=0.1), Fake(1))
    cohort = [Individual(k, k) for k in range(10)]
    for i, ev in zip(cohort, evo.evaluator(list(range(10)), evo.cfg)):
        i.evaluation = ev
    evo._test_leaders(cohort)
    best = max(cohort, key=lambda i: i.fitness)
    assert best.id == 3 and best.evaluation.complete
    assert not cohort[4].evaluation.complete


def test_parallel_and_resumed_runs_agree(tmp_path):
    a = Evolution(course())
    a.run(3)
    with Evaluator(3) as pool:
        b = Evolution(course(), pool)
        b.run(1)
        b = checkpoints.load(checkpoints.save(b, tmp_path / "c.json.gz"), pool)
        b.run(2)
    assert fingerprint(a) == fingerprint(b)
    assert [i.evaluation for i in a.population] == [i.evaluation for i in b.population]


def test_older_saves_keep_a_single_start(tmp_path):
    import gzip
    import json
    evo = Evolution(course())
    evo.advance()
    path = checkpoints.save(evo, tmp_path / "c.json.gz")
    d = json.loads(gzip.decompress(path.read_bytes()))
    for name in ("starts", "proof_starts"):
        del d["config"]["challenge"][name]
    del d["trials"]
    path.write_bytes(gzip.compress(json.dumps(d).encode()))
    old = checkpoints.load(path)
    assert (old.cfg.challenge.starts, old.cfg.challenge.proof_starts) == (1, 0)
    assert len(make_challenge(old.cfg).scenarios()) == 1


def test_reliability_is_a_repeatable_share():
    cfg = course()
    r = reliability(valid_genome(7), cfg, 4)
    assert 0 <= r <= 1 and r == reliability(valid_genome(7), cfg, 4)


# -- proof starts: what the best machine must pass to count as a solution -------------------------

WIN, FAIL = replace(BASE, success=True, progress=1.0), replace(BASE, progress=0.8)


class Scripted(Evaluator):
    """Genomes are numbers. Each passes the 5 normal starts, then as many proof starts as listed."""
    def __init__(self, passes: dict[int, int]) -> None:
        super().__init__(1)
        self.passes, self.proved = passes, []

    def prove(self, genome, cfg, first):
        self.proved.append(genome)
        k = self.passes[genome]
        return evaluation.judge(first.trials + first.trials[:1] * k + [FAIL] * (20 - k), cfg)


def cohort_of(evo, energies, trial=WIN):
    from mechgenesis.evolution.engine import Individual
    return [Individual(k, k, evaluation.judge([replace(trial, energy_used=e)] * 5, evo.cfg))
            for k, e in enumerate(energies)]


def test_proof_starts_are_new_places_within_the_same_stretch():
    challenge = make_challenge(course())
    normal, proof = challenge.offsets(), challenge.proof_offsets()
    assert len(proof) == 20 and len(challenge.scenarios()) == 25
    assert all(abs(x) < 0.1 for x in proof)
    assert min(abs(a - b) for a in proof for b in normal) > 0.004
    assert make_challenge(small_config()).proof_offsets() == []       # level ground needs none


def test_only_a_proven_machine_can_lead_as_solved():
    evo = Evolution(course(), Scripted({0: 19, 1: 0, 2: 20, 3: 20}))
    cohort = cohort_of(evo, [10, 20, 30, 40])                 # 0 is the thriftiest, so it leads first
    while evo._prove_best(cohort):
        pass
    best = max(cohort, key=lambda i: i.fitness)
    assert evo.evaluator.proved == [0, 1, 2]                  # stops at the first that passes them all
    assert best.id == 2 and best.fitness > 1 and best.evaluation.passed == 25
    assert cohort[1].fitness < cohort[0].fitness < 1          # one failure is too many, but fewer is better
    assert cohort[0].evaluation.passed == 24 and not cohort[0].evaluation.success
    assert evo.trials == 60 and not cohort[3].evaluation.proven


def test_nothing_is_proved_below_the_solved_band_or_when_switched_off():
    evo = Evolution(course(), Scripted({}))
    assert not evo._prove_best(cohort_of(evo, [10, 20], FAIL))
    evo.cfg.challenge.proof_starts = 0
    assert not evo._prove_best(cohort_of(evo, [10, 20]))
    assert evo.trials == 0


def easy(**evolution):
    """A course so short that machines solve it at once, so that proofs really happen."""
    cfg = course(population=16, mutation_mean=2.0, mutation_scale=1.0, **evolution)    # solved by generation 4 with these
    cfg.challenge.target_distance, cfg.challenge.difficulty = 0.15, 0.1
    return cfg


def test_real_runs_prove_their_winner_and_agree_across_workers_and_saves(tmp_path):
    a = Evolution(easy())
    a.run(4)
    solved = [h for h in a.history if h["best_fitness"] >= 1]
    assert solved and all(h["best_passed"] == h["best_starts"] == 25 for h in solved)
    with Evaluator(3) as pool:
        b = Evolution(easy(), pool)
        b.run(2)
        b = checkpoints.load(checkpoints.save(b, tmp_path / "c.json.gz"), pool)
        b.run(2)
    assert fingerprint(a) == fingerprint(b)
    assert [i.evaluation for i in a.population] == [i.evaluation for i in b.population]
    for i in a.population:
        assert a.lineage.records[i.id].fitness == i.fitness


@pytest.mark.parametrize("path, value", [
    ("challenge.target_distance", float("inf")), ("challenge.target_distance", 1e300),
    ("challenge.duration", float("inf")), ("challenge.duration", float("nan")), ("challenge.starts", 1e6),
    ("physics.muscle_give", float("inf")), ("evolution.population", "many"), ("body.length", (0.1, float("nan")))])
def test_impossible_numbers_in_a_file_are_refused(path, value):
    """JSON files may hold Infinity and NaN. These froze or crashed the window."""
    cfg = ExperimentConfig()
    enter(cfg, "wild")
    cfg.validate()
    section, name = path.split(".")
    setattr(getattr(cfg, section), name, value)
    with pytest.raises(ValueError, match=name):
        cfg.validate()
