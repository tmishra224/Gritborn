import json
import math

import pytest
from helpers import make_trial, small_config, two_bar, valid_genome

from mechgenesis.core.config import ExperimentConfig
from mechgenesis.core.randomness import stream
from mechgenesis.evolution.engine import Evolution
from mechgenesis.genetics.genome import DRIVES, SENSORS, Genome, IdAllocator, ReflexGene
from mechgenesis.genetics.mutation import duplication, mutate
from mechgenesis.genetics.validation import genome_errors
from mechgenesis.storage import checkpoints


def sensing_config(**evolution) -> ExperimentConfig:
    cfg = small_config(**evolution)
    cfg.body.sensors = True
    return cfg


def with_reflex(genome: Genome, **changes) -> Genome:
    r = dict(id=9, motor=3, kind="tilt", site=1, spot=(0.0, 0.0), aim=0.0, drive="torque",
             weight=1.0, gain=5.0, threshold=0.0)
    genome.reflexes[9] = ReflexGene(**{**r, **changes})
    return genome


def floating(cfg=None, joint=None, **reflex):
    """A two-bar machine 5 m up, without gravity or settling, carrying one sensor."""
    cfg = cfg or sensing_config()
    cfg.physics.gravity, cfg.physics.settle_time = 0.0, 0.0
    trial = make_trial(with_reflex(two_bar(motor=True, **(joint or {})), **reflex), cfg)
    for b in trial.bodies:
        b.position += (0, 5)
    return trial, trial.senses[0]


def read(sense) -> float:
    sense.signal()
    return sense.reading


# -- what each sensor measures ------------------------------------------------------------

def test_tilt_reads_the_direction_of_its_axis():
    trial, sense = floating(aim=math.pi / 2)
    for angle, expected in ((0, 1), (math.pi / 2, 0), (math.pi, -1)):
        trial.bodies[0].angle = angle
        assert read(sense) == pytest.approx(expected, abs=1e-9)


def test_joint_sensors_read_angle_from_rest_and_relative_speed():
    trial, sense = floating(kind="angle", site=3, joint=dict(angle=0.1 * math.pi))
    trial.bodies[1].angle = math.pi / 4
    assert read(sense) == pytest.approx(0.15)
    trial, sense = floating(kind="speed", site=3)
    trial.bodies[0].angular_velocity, trial.bodies[1].angular_velocity = -1.0, 4.0
    assert read(sense) == pytest.approx(5.0 / trial.cfg.body.max_joint_speed)


def test_contact_is_on_only_when_touching_the_ground():
    trial, sense = floating(kind="contact")
    assert read(sense) == 0
    trial = make_trial(with_reflex(two_bar(motor=True), kind="contact"), sensing_config())
    while trial.settling:
        trial.step()
    assert read(trial.senses[0]) == 1


def test_range_measures_distance_to_the_ground_and_ignores_its_own_bodies():
    trial, sense = floating(kind="range", aim=-math.pi / 2)
    assert read(sense) == 0                                   # nothing within reach
    for b in trial.bodies:
        b.position = b.position.x, 0.2
    assert read(sense) == pytest.approx(1 - 0.2 / trial.cfg.physics.sensor_reach, abs=1e-3)
    sense.gene.aim = 0.0                                      # along its own body and past the other
    assert read(sense) == 0


def test_battery_reads_the_energy_left():
    trial, sense = floating(kind="battery")
    trial.energy_left = 0.3 * trial.cfg.energy.budget
    assert read(sense) == pytest.approx(0.3)


# -- what a signal does -------------------------------------------------------------------

def test_torque_reflex_drives_a_motor_that_has_no_rhythm_within_its_limit():
    on = dict(joint=dict(amplitude=0.0), aim=math.pi / 2, gain=20.0)
    trial, _ = floating(**on)
    trial.step()
    assert trial.motors[0].torque == pytest.approx(1.0, rel=0.05)
    trial, _ = floating(joint=dict(amplitude=1.0, phase=math.pi / 2), aim=math.pi / 2, gain=20.0)
    for _ in range(20):
        trial.step()
        assert abs(trial.motors[0].torque) <= 1.0 + 1e-9      # rhythm plus reflex, still capped
    trial, _ = floating(**on, weight=0.0)
    trial.step()
    assert trial.motors[0].torque == pytest.approx(0, abs=1e-9)


def test_rhythm_reflex_can_stop_the_clock():
    trial, _ = floating(drive="rhythm", aim=math.pi / 2, gain=20.0, weight=-1.0,
                        joint=dict(frequency=2.0, phase=0.5))
    for _ in range(60):
        trial.step()
    m = trial.motors[0]
    assert m.omega * trial.time + m.shift == pytest.approx(0, abs=0.01)


def test_a_reflex_of_no_weight_changes_nothing_but_its_power_use():
    cfg = sensing_config()
    cfg.energy.sensor_power = 0.0
    blind = make_trial(two_bar(motor=True), cfg).run()
    seeing = make_trial(with_reflex(two_bar(motor=True), weight=0.0), cfg).run()
    assert seeing.displacement == pytest.approx(blind.displacement, abs=1e-6)
    cfg.energy.sensor_power = 0.5
    costly = make_trial(with_reflex(two_bar(motor=True), weight=0.0), cfg).run()
    assert costly.energy_used - seeing.energy_used == pytest.approx(0.5 * 2.0, rel=0.02)


def test_sensors_are_read_equally_often_at_any_timestep():
    for divide in (1, 2, 4):
        cfg = sensing_config()
        trial = make_trial(with_reflex(two_bar(motor=True)), cfg, cfg.physics.timestep / divide)
        count, original = [], trial._sense
        trial._sense = lambda: (count.append(1), original())
        trial.run()
        assert len(count) == pytest.approx(cfg.physics.sense_rate * cfg.challenge.duration, abs=1)


def test_a_machine_cannot_sense_the_target():
    def path(target):
        cfg = sensing_config()
        cfg.challenge.target_distance = target
        g = valid_genome(5, cfg)
        for i, kind in enumerate(SENSORS):
            site = next(iter(g.joints if kind in ("angle", "speed") else g.bodies))
            motor = next(iter(g.joints))
            g.joints[motor].motor = True
            g.reflexes[900 + i] = ReflexGene(900 + i, motor, kind, site, (0.5, 0.5), 0.3,
                                             DRIVES[i % 2], 0.8, 4.0, 0.1)
        trial = make_trial(g, cfg)
        for _ in range(700):
            trial.step()
        return trial.com()
    assert path(5.0) == path(50.0)


def test_random_sensing_machines_obey_the_physics():
    cfg, reflexes = sensing_config(), 0
    cfg.body.initial_reflexes = (3, 6)
    for s in range(40):
        g = valid_genome(s, cfg)
        reflexes += len(g.active_reflexes())
        for divide in (1, 2):
            result = make_trial(g, cfg, cfg.physics.timestep / divide).run()
            assert result.valid, result.reason
    assert reflexes > 60


# -- genes --------------------------------------------------------------------------------

def test_mutation_chains_with_sensors_stay_valid_and_reach_every_kind():
    cfg, ids = sensing_config(mutation_mean=4), IdAllocator()
    g, kinds, drives, deleted = valid_genome(1, cfg, ids), set(), set(), False
    for i in range(1500):
        before = g.to_dict()
        child, log = mutate(g, stream(2, "senses", i), ids, cfg.body, cfg.evolution)
        assert g.to_dict() == before
        assert genome_errors(child, cfg.body) == []
        assert Genome.from_dict(json.loads(json.dumps(child.to_dict()))) == child
        kinds |= {r.kind for r in child.reflexes.values()}
        drives |= {r.drive for r in child.reflexes.values()}
        deleted |= any(text.startswith("deleted reflex") for _, text in log)
        g = child
    assert kinds == set(SENSORS) and drives == set(DRIVES) and deleted


@pytest.mark.parametrize("changes, message", [
    (dict(motor=8), "missing part"), (dict(site=8), "missing part"),
    (dict(kind="angle", site=1), "missing part"), (dict(kind="target"), "unknown kind"),
    (dict(weight=1.5), "out of range"), (dict(gain=0.0), "out of range"),
    (dict(aim=math.nan), "non-finite"), (dict(spot=(2.0, 0.0)), "out of range"),
])
def test_validation_catches_bad_reflexes(changes, message):
    lim = sensing_config().body
    assert genome_errors(with_reflex(two_bar(motor=True)), lim) == []
    errors = genome_errors(with_reflex(two_bar(motor=True), **changes), lim)
    assert any(message in e for e in errors), errors


def test_duplicating_a_limb_copies_its_reflexes():
    lim = sensing_config().body
    for i in range(50):
        g = with_reflex(two_bar(motor=True), kind="contact", site=2)
        if duplication(g, stream(1, "copy", i), IdAllocator(100), lim, 1.0) and len(g.bodies) == 3:
            twin = next(r for r in g.reflexes.values() if r.id != 9)
            assert twin.origin == 9 and twin.motor not in (3,) and twin.site not in (1, 2)
            return
    raise AssertionError("the limb was never duplicated")


def test_blind_experiments_never_grow_sensors_and_old_saves_stay_blind(tmp_path):
    evo = Evolution(small_config(mutation_mean=5))
    evo.advance()
    evo.advance()
    assert not any(i.genome.reflexes for i in evo.population)
    path = tmp_path / "checkpoint.json.gz"
    checkpoints.save(evo, path)
    import gzip
    d = json.loads(gzip.decompress(path.read_bytes()))
    del d["config"]["body"]["sensors"]
    path.write_bytes(gzip.compress(json.dumps(d).encode()))
    assert checkpoints.load(path).cfg.body.sensors is False


def test_genomes_from_before_sensors_still_load():
    d = two_bar().to_dict()
    del d["reflexes"]
    assert Genome.from_dict({**d, "schema": 1}) == two_bar()
