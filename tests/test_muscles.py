"""Muscles: elastic motors that hold a pose. They must be strong only within their limits, and never free."""
import math

import pytest
from helpers import make_trial, small_config, two_bar, valid_genome

from mechgenesis.core.config import ExperimentConfig
from mechgenesis.core.randomness import stream
from mechgenesis.core.worlds import enter
from mechgenesis.challenges.base import make_challenge
from mechgenesis.environments.terrain import growing
from mechgenesis.physics.world import Trial


def muscular(**settings) -> ExperimentConfig:
    cfg = small_config()
    cfg.body.muscles = True
    for k, v in settings.items():
        setattr(cfg.challenge, k, v)
    return cfg


def angle(trial) -> float:
    return trial.bodies[1].angle - trial.bodies[0].angle


def test_a_muscle_holds_its_pose_until_the_weight_is_too_much():
    cfg = muscular()
    bent = dict(angle=1.2, motor=True, amplitude=0.0)

    def final(torque: float) -> float:
        trial = make_trial(two_bar(**bent, max_torque=torque), cfg)
        trial.run()
        return angle(trial)

    bar = make_trial(two_bar(), cfg).phenotype.parts[1]
    needed = bar.mass * 9.81 * bar.gene.length / 2              # to hold one bar out level
    assert final(2 * needed) == pytest.approx(1.2, abs=cfg.physics.muscle_give + 0.05)
    assert abs(final(0.1 * needed)) < 0.3                       # too weak: it falls flat
    cfg.body.muscles = False
    assert abs(final(2 * needed)) < 0.3                         # a plain motor holds nothing


def test_a_muscle_follows_its_rhythm_within_its_torque_and_speed():
    cfg = muscular()
    trial = make_trial(two_bar(motor=True, amplitude=0.8, lower=-1.0, upper=1.0, max_torque=2.0,
                               max_speed=6.0, frequency=1.0), cfg)
    angles, aims = [], []
    while not trial.done:
        trial.step()
        m = trial.motors[0]
        assert abs(m.torque) <= 2.0 + 1e-9
        aims.append(m.aim)
        angles.append(angle(trial))
    assert max(abs(b - a) for a, b in zip(aims, aims[1:])) <= 6.0 * trial.dt + 0.02
    assert max(angles) - min(angles) > 0.6                      # it really moves the joint


def test_a_muscle_goes_limp_when_the_battery_is_empty():
    cfg = muscular()
    cfg.energy.budget = 0.5
    trial = make_trial(two_bar(angle=1.2, motor=True, max_torque=2.0, lower=-1.0, upper=1.0), cfg)
    while not trial.done:
        trial.step()
    assert trial.energy_left <= 0
    assert trial.motors[0].torque == pytest.approx(0.0, abs=1e-6)


def test_all_mechanical_energy_comes_from_the_battery():
    """What the machine gains must have been paid for, whatever shape it has and however fine the steps."""
    cfg = ExperimentConfig()
    enter(cfg, "wild")
    cfg.body.initial_bodies = (3, 8)                            # many muscles, the harder case
    cfg.challenge.duration, cfg.challenge.patience = 4.0, 0.0
    challenge = make_challenge(cfg)
    scenario = challenge.scenarios()[0]
    paid = 0
    for seed in range(30):
        for dt in (cfg.physics.timestep, cfg.physics.timestep / 2):
            r = Trial(valid_genome(seed, cfg), cfg, challenge, scenario, dt).run()
            assert r.reason != "unexplained energy gain"
            assert r.energy_excess < cfg.physics.energy_tolerance
            assert r.energy_used >= r.motor_work
            paid += r.motor_work > 0.1
    assert paid > 30                                            # the muscles did do work


def test_muscles_behave_the_same_however_finely_time_is_cut():
    """Stiff muscles on light parts once gained distance from the coarse step, and evolution exploited it."""
    cfg = ExperimentConfig()
    enter(cfg, "boulders")
    cfg.body.initial_bodies = (3, 8)        # many muscles; in 40 smaller machines one lucky tumble decides the sum
    cfg.challenge.patience = 0.0
    cfg.challenge.duration = 4.0
    challenge = make_challenge(cfg)
    scenario = challenge.scenarios()[0]
    coarse = fine = 0.0
    for seed in range(40):
        genome = valid_genome(seed, cfg)
        muscles = Trial(genome, cfg, challenge, scenario)._muscles
        for m, *_ in muscles:
            light = 1 / (1 / m.a.moment + 1 / m.b.moment)
            assert (m.stiffness / light) ** 0.5 * cfg.physics.timestep <= 0.5 + 1e-9
        coarse += abs(Trial(genome, cfg, challenge, scenario).run().displacement)
        fine += abs(Trial(genome, cfg, challenge, scenario, cfg.physics.timestep / 4).run().displacement)
    assert coarse == pytest.approx(fine, rel=0.25)


def test_demanding_worlds_test_at_two_precisions():
    for name in ("canyons", "boulders", "wild", "leap"):
        cfg = ExperimentConfig()
        enter(cfg, name)
        challenge = make_challenge(cfg)
        assert [s.finer for s in challenge.scenarios()[:5]] == [1, 2, 1, 2, 1]
        assert [s.finer for s in challenge.scenarios([0.01, 0.02])] == [1, 1]
        trials = [make_trial(two_bar(), cfg), Trial(two_bar(), cfg, challenge, challenge.scenarios()[1])]
        assert trials[1].dt == trials[0].dt / 2
    cfg = ExperimentConfig()
    cfg.challenge.name = "obstacles"
    assert {s.finer for s in make_challenge(cfg).scenarios()} == {1}


def test_the_faster_check_for_sinking_agrees_with_its_definition():
    rng = stream(7, "sinking")
    for seed in range(3):
        t = growing(seed, 30.0, ("gap", "rubble"))
        for _ in range(3000):
            x, y, margin = rng.uniform(-3, 33), rng.uniform(-1.0, 1.0), rng.choice([0.01, 0.03])
            depth = min(t.height(x - margin), t.height(x), t.height(x + margin)) - y
            assert t.deeper(x, y, margin) == (depth > margin)


def test_senses_can_drive_muscles():
    cfg = ExperimentConfig()
    enter(cfg, "wild")
    cfg.body.sensors = True
    cfg.challenge.duration = 3.0
    wired = 0
    for seed in range(60):
        trial = make_trial(valid_genome(seed, cfg), cfg)
        wired += any(m.pushes is not None for m in trial.motors)
        result = trial.run()
        assert math.isfinite(result.displacement) and result.reason != "unexplained energy gain"
    assert wired
