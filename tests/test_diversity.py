import gzip
import json

import numpy as np
import pytest
from helpers import small_config, valid_genome
from test_evolution import fingerprint

from mechgenesis.core.randomness import stream
from mechgenesis.evolution.diversity import cluster, niche, species_elites, species_parent
from mechgenesis.evolution.engine import Evolution
from mechgenesis.evolution.evaluation import INVALID
from mechgenesis.experiments.compare import compare
from mechgenesis.genetics.genome import IdAllocator
from mechgenesis.storage import checkpoints

METHODS = ["species", "niches"]


def run(generations=4, **evolution):
    evo = Evolution(small_config(**evolution))
    evo.run(generations)
    return evo


def test_relatives_share_a_species_and_strangers_do_not():
    a, b = valid_genome(1), valid_genome(2, ids=IdAllocator(500))
    near = a.copy()
    next(iter(near.bodies.values())).length *= 0.95
    assert cluster([a, b, near], 0.25) == [[0, 2], [1]]


def test_numbers_give_a_species_no_advantage():
    """90 clones and 10 loners of equal fitness: plain tournaments pick clones 90% of the time."""
    cfg, rng = small_config().evolution, stream(1, "s")
    species = [list(range(90)), *([i] for i in range(90, 100))]
    picks = [species_parent(np.ones(100), species, rng, cfg) for _ in range(3000)]
    assert np.mean(np.array(picks) < 90) == pytest.approx(1 / 11, abs=0.03)


def test_fitter_species_still_breed_more():
    cfg, rng = small_config().evolution, stream(1, "s")
    fit = np.array([1.5, 1.5, 0.1, INVALID])
    picks = [species_parent(fit, [[0, 1], [2], [3]], rng, cfg) for _ in range(2000)]
    assert np.mean(np.array(picks) < 2) > 0.85


def test_elites_cover_species_before_repeating():
    assert species_elites([[0, 1, 2], [3], [4, 5]], 2) == [0, 3]
    assert species_elites([[0, 1, 2], [3]], 4) == [0, 3, 1, 2]


@pytest.mark.parametrize("method", METHODS)
def test_budget_best_and_reproducibility(method):
    plain, a, b = (run(elite_fraction=0.2, diversity=m) for m in ("none", method, method))
    assert fingerprint(a) == fingerprint(b)
    assert a.evaluations == plain.evaluations
    best = [h["best_fitness"] for h in a.history]
    assert best == sorted(best)


@pytest.mark.parametrize("method", METHODS)
def test_checkpoint_resume(method, tmp_path):
    whole, first = run(5, diversity=method), run(2, diversity=method)
    resumed = checkpoints.load(checkpoints.save(first, tmp_path / "c.json.gz"))
    resumed.run(3)
    assert fingerprint(resumed) == fingerprint(whole)
    assert resumed.archive.keys() == whole.archive.keys()


def test_archive_holds_the_best_of_each_niche_ever_seen():
    evo = Evolution(small_config(diversity="niches"))
    best = {}
    for _ in range(5):
        evo.advance()
        for i in evo.population:
            if i.fitness > INVALID:
                best[niche(i.genome)] = max(best.get(niche(i.genome), -9), i.fitness)
        assert {k: i.fitness for k, i in evo.archive.items()} == best
    assert all(evo.lineage.records[i.id].genome is not None for i in evo.archive.values())
    dead = {f for _, f in evo.extinctions}
    assert not dead & {evo.lineage.records[i.id].founder for i in evo.archive.values()}


@pytest.mark.parametrize("method", METHODS)
def test_changed_environment_discards_old_scores(method):
    evo = run(2, diversity=method)
    evo.cfg = evo.cfg.copy()
    evo.cfg.physics.gravity, evo.must_reevaluate = 3.0, True
    before = evo.evaluations
    evo.advance()
    assert evo.evaluations == before + 10
    alive = {i.id for i in evo.population}
    assert all(i.id in alive for i in evo.archive.values())


def test_older_checkpoints_load_and_keep_their_rules(tmp_path):
    path = checkpoints.save(run(2, diversity="none"), tmp_path / "c.json.gz")
    data = json.loads(gzip.decompress(path.read_bytes()))
    del data["archive"], data["config"]["evolution"]["diversity"]
    del data["config"]["evolution"]["species_threshold"]
    for h in data["history"]:
        del h["species"]
    path.write_bytes(gzip.compress(json.dumps(data).encode()))
    evo = checkpoints.load(path)
    assert evo.cfg.evolution.diversity == "none"
    evo.advance()
    checkpoints.write_metrics(evo.history, tmp_path / "m.csv")


def test_compare_matches_a_direct_run(tmp_path):
    report = compare(small_config(), [1], 2, 2, ["evolution", "niches"], tmp_path / "r.json")
    assert [r["condition"] for r in report["runs"]] == ["evolution", "niches"]
    assert report["runs"][0]["fitness"] == run(2, diversity="none").history[-1]["best_fitness"]
