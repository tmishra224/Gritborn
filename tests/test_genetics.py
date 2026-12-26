import gzip
import json
import math

import pytest
from helpers import small_config, two_bar, valid_genome

from mechgenesis.core.config import MATERIALS, MODES, ExperimentConfig
from mechgenesis.core.randomness import stream
from mechgenesis.evolution.engine import Evolution
from mechgenesis.genetics.genome import Genome, IdAllocator, genetic_distance
from mechgenesis.genetics.mutation import OPERATORS, mutate
from mechgenesis.genetics.validation import genome_errors, is_valid
from mechgenesis.morphology.development import develop
from mechgenesis.storage import checkpoints

LIM = ExperimentConfig().body


def test_serialisation_round_trip():
    for s in range(30):
        g = valid_genome(s)
        assert Genome.from_dict(json.loads(json.dumps(g.to_dict()))) == g


def test_unknown_schema_is_rejected():
    with pytest.raises(ValueError):
        Genome.from_dict({**two_bar().to_dict(), "schema": 99})


@pytest.mark.parametrize("break_it, message", [
    (lambda g: setattr(g.bodies[1], "length", -1.0), "dimensions"),
    (lambda g: setattr(g.bodies[1], "length", math.nan), "non-finite"),
    (lambda g: setattr(g.joints[3], "child", 9), "missing body"),
    (lambda g: setattr(g.joints[3], "parent", 2), "not connected"),
    (lambda g: g.joints.clear(), "not connected"),
    (lambda g: setattr(g.joints[3], "max_torque", 50.0), "actuator"),
    (lambda g: setattr(g.joints[3], "parent_anchor", (3.0, 0.0)), "anchor"),
    (lambda g: setattr(g.joints[3], "enabled", False), "expressed bodies"),
])
def test_validation_catches(break_it, message):
    g = two_bar()
    assert genome_errors(g, LIM) == []
    break_it(g)
    assert any(message in e for e in genome_errors(g, LIM))


def test_long_mutation_chains_stay_valid_and_leave_the_parent_untouched():
    cfg, ids = ExperimentConfig(), IdAllocator()
    cfg.body.sensors = True
    cfg.evolution.mutation_mean = 4
    g, seen = valid_genome(1, cfg, ids), set()
    for i in range(1500):
        before = g.to_dict()
        child, log = mutate(g, stream(2, "chain", i), ids, cfg.body, cfg.evolution)
        assert g.to_dict() == before
        assert genome_errors(child, cfg.body) == []
        seen |= {name for name, _ in log}
        g = child
    assert seen == set(OPERATORS)


def test_no_mutation_means_an_exact_copy():
    cfg = small_config(mutation_mean=0)
    g = valid_genome(3)
    child, log = mutate(g, stream(1, "x"), IdAllocator(999), cfg.body, cfg.evolution)
    assert child == g and child is not g and log == []


@pytest.mark.parametrize("mode", ["fixed_topology", "no_controller"])
def test_modes_switch_operators_off(mode):
    cfg = small_config(mode=mode, mutation_mean=20)
    ids = IdAllocator(1000)
    g = valid_genome(4)
    for i in range(50):
        g, log = mutate(g, stream(1, "m", i), ids, cfg.body, cfg.evolution)
        assert not {n for n, _ in log} & set(MODES[mode])


def test_duplicates_remember_their_origin():
    g = two_bar()
    OPERATORS["duplication"](g, stream(1, "d"), IdAllocator(10), LIM, 1.0)
    assert is_valid(g, LIM)
    assert [b.origin for b in g.bodies.values()] == [None, None, 2]


def test_development_is_deterministic_and_joints_meet():
    for s in range(30):
        g = valid_genome(s)
        a = develop(g)
        assert a == develop(g)
        for link in a.links:
            ends = []
            for part, (u, v) in ((a.parts[link.parent], link.parent_local),
                                 (a.parts[link.child], link.child_local)):
                c, sn = math.cos(part.angle), math.sin(part.angle)
                ends.append((part.x + c * u - sn * v, part.y + sn * u + c * v))
            assert ends[0] == pytest.approx(ends[1], abs=1e-9)


def test_mass_and_inertia():
    p = develop(two_bar()).parts[0]
    m = 0.5 * 0.05 * 0.04 * MATERIALS["wood"]
    assert p.mass == pytest.approx(m)
    assert p.inertia == pytest.approx(m * (0.5 ** 2 + 0.05 ** 2) / 12)


def test_genetic_distance():
    a, b = valid_genome(1), valid_genome(2, ids=IdAllocator(500))
    assert genetic_distance(a, a) == 0
    assert genetic_distance(a, b) == 1
    c = a.copy()
    next(iter(c.bodies.values())).length *= 0.9
    assert 0 < genetic_distance(a, c) < 0.2


@pytest.mark.parametrize("lean", [True, False])
def test_bodies_do_not_grow_unless_selection_wants_them_to(lean):
    """Mutation alone, nobody selected. Under the old rule bodies doubled, whatever the world was like."""
    cfg = ExperimentConfig()
    cfg.body.initial_bodies, cfg.body.max_bodies, cfg.body.max_genes = (2, 3), 20, 40
    cfg.evolution.lean = lean
    if not lean:                      # the old rule, with the mutations of its time
        cfg.evolution.mutation_mean, cfg.evolution.mutation_scale = 2.0, 1.0
    sizes = []
    for seed in range(60):
        rng, ids = stream(seed, "nobody selected"), IdAllocator()
        genome = valid_genome(seed, cfg, ids)
        for _ in range(60):
            genome, _ = mutate(genome, rng, ids, cfg.body, cfg.evolution)
        sizes.append(len(genome.expressed()[0]))
    average = sum(sizes) / len(sizes)
    assert average < 3.2 if lean else average > 4.3        # they start at 2.5 on average


def test_a_save_from_before_keeps_the_old_mutations(tmp_path):
    evo = Evolution(small_config())
    evo.cfg.fitness.mass, evo.cfg.fitness.complexity = 0.1, 0.05
    evo.advance()
    path = checkpoints.save(evo, tmp_path / "old.json.gz")
    data = json.loads(gzip.decompress(path.read_bytes()))
    assert data["config"]["evolution"].pop("lean") is True and data["config"]["evolution"].pop("fine_from") == 20
    path.write_bytes(gzip.compress(json.dumps(data).encode()))
    loaded = checkpoints.load(path).cfg
    assert (loaded.fitness.mass, loaded.fitness.complexity) == (0.1, 0.05)      # as saved, not as usual today
    old = loaded.evolution
    assert old.lean is False and old.at(500) is old         # and never halves them
