import math

import pytest
from helpers import make_trial, small_config, two_bar, valid_genome

from mechgenesis.core.config import ExperimentConfig


def test_free_fall_matches_analytic_solution():
    trial = make_trial(two_bar(), small_config())
    for b in trial.bodies:
        b.position += (0, 20)
    y0, n = trial.com()[1], 120
    for _ in range(n):
        trial.space.step(trial.dt)
    # Chipmunk moves, then accelerates: the drop is g*dt^2*n(n-1)/2, converging to g*t^2/2.
    assert y0 - trial.com()[1] == pytest.approx(9.81 * trial.dt ** 2 * n * (n - 1) / 2, rel=1e-6)


def test_sliding_friction_matches_analytic_solution():
    cfg = small_config()
    trial = make_trial(two_bar(lower=0.0, upper=0.0), cfg)
    for _ in range(240):
        trial.space.step(trial.dt)
    x0, v0 = trial.com()[0], 2.0
    for b in trial.bodies:
        b.velocity = (v0, 0)
    for _ in range(480):
        trial.space.step(trial.dt)
    expected = v0 ** 2 / (2 * cfg.physics.friction * cfg.physics.gravity)
    assert trial.com()[0] - x0 == pytest.approx(expected, rel=0.05)


def free_two_bar(cfg, **joint):
    """A powered two-bar floating without gravity."""
    cfg.physics.gravity, cfg.physics.settle_time = 0.0, 0.0
    cfg.physics.joint_damping = 0.0
    trial = make_trial(two_bar(motor=True, **joint), cfg)
    for b in trial.bodies:
        b.position += (0, 5)
    return trial


def test_motor_respects_torque_and_speed_limits():
    trial = free_two_bar(small_config(), max_torque=0.5, max_speed=4.0)
    m = trial.motors[0]
    top_speed = top_torque = 0.0
    while not trial.done:
        trial.step()
        top_torque = max(top_torque, abs(m.torque))
        top_speed = max(top_speed, abs(m.b.angular_velocity - m.a.angular_velocity))
    assert 0.3 < top_torque <= 0.5 + 1e-9
    assert 3.5 < top_speed <= 4.0 * 1.05


def test_motor_work_becomes_kinetic_energy():
    trial = free_two_bar(small_config(), max_torque=0.02, max_speed=10.0, frequency=0.1,
                         phase=math.pi / 2)
    for _ in range(24):
        trial.step()
    assert trial.motor_work > 1e-4
    assert trial.mechanical_energy() == pytest.approx(trial.motor_work, rel=0.05)


def test_internal_motor_cannot_move_centre_of_mass_or_spin_the_whole():
    trial = free_two_bar(small_config())
    x0, y0 = trial.com()
    while not trial.done:
        trial.step()
    assert trial.com() == pytest.approx((x0, y0), abs=1e-6)


def test_energy_accounting_and_cutoff():
    cfg = small_config()
    cfg.energy.budget = 0.6
    trial = free_two_bar(cfg)
    while trial.energy_left > 0 and not trial.done:
        trial.step()
    expected = trial.motor_work / cfg.energy.motor_efficiency + cfg.energy.idle_power * trial.time
    assert trial.energy_used == pytest.approx(0.6)
    assert expected == pytest.approx(0.6, abs=0.05)
    trial.step()
    assert trial.motors[0].torque == 0


def test_unpowered_machines_stay_put_and_never_gain_energy():
    cfg = ExperimentConfig()
    cfg.challenge.duration = 5
    for s in range(8):
        g = valid_genome(s)
        for j in g.joints.values():
            j.motor = False
        r = make_trial(g, cfg).run()
        assert r.valid and r.motor_work == 0
        assert abs(r.displacement) < 0.6      # at most a late topple, never travel


def test_solver_exploits_are_detected():
    cfg = small_config()
    trial = make_trial(two_bar(), cfg)
    for _ in range(24):
        trial.step()
    trial.bodies[0].velocity += (6, 0)        # energy from nowhere
    result = trial.run()
    assert not result.valid and result.reason == "unexplained energy gain"
    assert result.displacement == 0

    trial = make_trial(two_bar(), cfg)
    trial.bodies[0].position += (3, 0)
    assert not trial.run().valid


def test_smaller_timestep_agrees():
    cfg = small_config()
    g = two_bar(motor=True, max_torque=0.3)
    a, b = make_trial(g, cfg).run(), make_trial(g, cfg, 1 / 960).run()
    assert a.valid and b.valid
    assert a.energy_used == pytest.approx(b.energy_used, rel=0.15)
    assert a.time == pytest.approx(b.time, abs=0.01)


@pytest.mark.parametrize("challenge", ["locomotion", "obstacles"])
def test_trials_are_reproducible(challenge):
    cfg = small_config()
    cfg.challenge.name = challenge
    g = valid_genome(5)
    assert make_trial(g, cfg).run() == make_trial(g, cfg).run()
