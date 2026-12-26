"""The demanding worlds: one growing hardship each, and rules that favour no kind of body."""

import pytest
from helpers import make_trial, small_config, two_bar, valid_genome

from mechgenesis.core.config import CHALLENGES, ExperimentConfig
from mechgenesis.core.worlds import WORLDS, endless, enter
from mechgenesis.challenges.base import make_challenge
from mechgenesis.environments.terrain import caves, growing, mountain, uneven
from mechgenesis.evolution.engine import Evolution
from mechgenesis.evolution.fitness import fitness
from mechgenesis.morphology.development import develop
from mechgenesis.physics.habits import Habits
from mechgenesis.physics.world import Trial, TrialResult
from mechgenesis.storage import checkpoints
from mechgenesis.storage.library import EXAMPLES


def demanding(name="wild") -> ExperimentConfig:
    cfg = small_config()
    enter(cfg, name)
    return cfg


def test_every_challenge_is_a_world_and_leaving_one_undoes_it():
    assert [w.challenge for w in WORLDS] == list(CHALLENGES)
    for w in WORLDS:
        cfg = ExperimentConfig()
        enter(cfg, w.challenge)
        cfg.validate()
        assert ExperimentConfig.from_dict(cfg.to_dict()) == cfg
        enter(cfg, "locomotion")
        assert cfg == ExperimentConfig()


def test_changing_worlds_keeps_what_the_person_chose():
    cfg = ExperimentConfig()
    cfg.challenge.duration, cfg.physics.gravity = 12.0, 3.0
    enter(cfg, "obstacles")
    assert (cfg.challenge.duration, cfg.physics.gravity) == (12.0, 3.0)
    enter(cfg, "wild")
    enter(cfg, "leap")
    assert cfg.physics.gravity == 3.0 and cfg.challenge.target_distance == 2.0


@pytest.mark.parametrize("kinds", [("gap",), ("rubble",), ("gap", "rubble")])
def test_obstacles_keep_growing(kinds):
    for seed in range(5):
        t = growing(seed, 30.0, kinds)
        assert t.sections == growing(seed, 30.0, kinds).sections
        assert all(a.x1 == pytest.approx(b.x0) for a, b in zip(t.sections, t.sections[1:]))
        first = [s for s in t.sections if 0.7 <= s.x0 < 4]
        last = [s for s in t.sections if 10 <= s.x0 < 16]
        if "gap" in kinds:
            def width(part):
                return max(s.x1 - s.x0 for s in part if s.y0 < 0)
            assert 0.1 < width(first) < 0.45 < 0.9 < width(last)
        if "rubble" in kinds:
            assert max(s.y0 for s in first) < 0.25 < 0.5 < max(s.y0 for s in last)


def test_only_the_hardship_differs_between_demanding_worlds():
    """Otherwise a difference between their machines could come from the body rules."""
    demanded = [w for w in WORLDS if w.settings]
    assert len(demanded) == 8 and demanded[0].challenge == "plain"
    for w in demanded:
        assert {k: v for k, v in w.settings.items() if k.startswith(("body.", "energy.", "fitness."))} == {
            k: v for k, v in demanded[0].settings.items() if k.startswith(("body.", "energy.", "fitness."))}
        assert w.challenge == "leap" or w.settings == demanded[0].settings
        assert {len(i.genome.bodies) for i in Evolution(demanding(w.challenge))._founders()} <= {2, 3}


def test_ready_made_evolutions_keep_the_mutations_they_began_with():
    """The usual settings became bolder on 2026-12-25. Going on with an older evolution must not change its rules."""
    usual, saves = ExperimentConfig().evolution, sorted(EXAMPLES.glob("*.json.gz"))
    assert len(saves) == 13 and (usual.mutation_mean, usual.mutation_scale, usual.fine_from) == (4.0, 2.0, 20)
    for path in saves:
        evo = checkpoints.load(path)
        began = evo.cfg.evolution.at(500)
        assert (began.mutation_mean, began.mutation_scale) == (2.0, 1.0), path.name
        if any(h["success_rate"] for h in evo.history):         # machines arrive, so the score's weights matter
            assert evo.cfg.fitness == ExperimentConfig().fitness, path.name


def test_no_world_rewards_a_complex_body():
    """Complexity has to be the machines' own answer. Short bars, a load, or ground that drains a belly once made
    it pay everywhere, even where nothing was in the way."""
    usual = ExperimentConfig()
    for w in WORLDS:
        cfg = ExperimentConfig()
        enter(cfg, w.challenge)
        for section, names in (("body", ("length", "width", "thickness", "max_torque", "max_joint_speed", "load",
                                         "max_total_mass", "motor_probability")),
                               ("energy", ("budget", "ground_drain", "motor_efficiency", "idle_power"))):
            for name in names:
                assert getattr(getattr(cfg, section), name) == getattr(getattr(usual, section), name), (w.title, name)
        assert cfg.body.load == cfg.energy.ground_drain == 0 and cfg.evolution.lean
        assert cfg.fitness == usual.fitness and cfg.evolution == usual.evolution
        if w.settings:
            assert cfg.body.initial_bodies == (2, 3)


def test_the_score_never_prefers_more_parts():
    cfg = ExperimentConfig()
    for success in (False, True):
        few, many = (TrialResult(True, "", success, 0.5, 5.0, 10.0, 5.0, 5.0, 1.0, parts, 1, 1.0, 0.0)
                     for parts in (2, 12))
        assert fitness(few, cfg) >= fitness(many, cfg)
        assert success or fitness(few, cfg) == fitness(many, cfg)


def test_the_mountain_gets_steeper_and_the_roof_lower():
    for seed in range(5):
        t = mountain(seed, 30.0)
        slopes = [(s.y1 - s.y0) / (s.x1 - s.x0) for s in t.sections if s.x1 < 32]
        assert max(slopes[:4]) < 0.25 and min(slopes[-10:]) > 1.5
        t = caves(seed, 30.0)
        assert t.roof[0].y0 > 0.4 and t.roof[-1].y0 == t.lowest_roof == 0.03
        assert all(a.x1 == b.x0 for a, b in zip(t.roof, t.roof[1:]))
        assert t.buried(3.0, 1.0, 0.05) and not t.buried(3.0, 0.0, 0.05) and not t.buried(0.5, 1.0, 0.05)


def test_nothing_gets_through_a_roof():
    cfg = demanding("caves")
    cfg.challenge.duration = cfg.challenge.patience = 4.0
    trial = make_trial(two_bar(), cfg)
    for b in trial.bodies:                                # throw it up and forwards, under the rock
        b.position += (2.5, 0.0)
    while not trial.done:
        if trial.steps % 200 == 0:
            for b in trial.bodies:
                b.velocity = 1.0, 4.0
        trial.step()
        assert trial.com()[1] < 0.5
    assert "penetration" not in trial.reason


def test_an_earthquake_grows_differs_between_starts_and_creates_no_energy():
    cfg = demanding("quake")
    challenge = make_challenge(cfg)
    scenarios = challenge.scenarios()
    assert len({s.quake for s in scenarios}) == len(scenarios) and challenge.scenarios()[3].quake == scenarios[3].quake
    shaking = scenarios[0].quake
    early, late = (max(abs(shaking.sway(t / 100)[0]) for t in range(a, b)) for a, b in ((0, 200), (1000, 1200)))
    assert 0 < early < 0.45 < 0.9 < late < 2.5
    cfg.challenge.patience = 0.0
    excess = []
    for divide in (1, 4):                                 # with and without a finer step
        trial = Trial(two_bar(), cfg, challenge, scenarios[0], cfg.physics.timestep / divide)
        for m in trial.motors:
            m.amplitude = 0.0                             # nobody at the wheel: only the ground moves it
        result = trial.run()
        assert result.valid and trial.sway != (0.0, 0.0) and abs(trial._net_work) > 1
        excess.append(result.energy_excess)
    assert excess[0] < 0.5 and excess[1] < excess[0] / 2  # rounding shrinks with the step, a wrong sum would not


def test_an_earthquake_shakes_the_ground_without_moving_it_away():
    """One that did carried machines along that lay still, and evolution would have learned to ride it."""
    for s in make_challenge(demanding("quake")).scenarios():
        speed = drift = 0.0
        for i in range(12000):                            # m/s and m, over 12 s
            speed += 9.81 * s.quake.sway(i / 1000)[0] / 1000
            drift += speed / 1000
        assert abs(drift) < 1.0


def test_the_load_is_carried_by_the_first_body_only():
    g = two_bar()
    plain, loaded = develop(g), develop(g, 1.5)
    assert loaded.parts[0].mass == pytest.approx(plain.parts[0].mass + 1.5)
    assert loaded.parts[1].mass == plain.parts[1].mass
    assert develop(g, 0.0) == plain
    cfg = small_config()
    cfg.body.load = 1.5
    assert make_trial(g, cfg).run().mass == pytest.approx(plain.mass + 1.5)


def test_ground_drains_the_battery_only_while_the_first_body_touches_it():
    cfg = small_config()
    lying = make_trial(two_bar(), cfg).run().energy_used
    cfg.energy.ground_drain = 10.0
    assert make_trial(two_bar(), cfg).run().energy_used == pytest.approx(lying + 20.0, abs=1.0)
    trial = make_trial(two_bar(), cfg)                       # the same machine, held in the air
    trial.space.gravity = (0, 0)
    for b in trial.bodies:
        b.position += (0, 1.0)
    trial.scenario = type(trial.scenario)(trial.scenario.terrain, 0.0, trial.scenario.friction)
    trial._energy_floor = trial.mechanical_energy()
    assert trial.run().energy_used == pytest.approx(lying, abs=0.01)


def test_falling_into_a_chasm_ends_a_trial():
    cfg = demanding("canyons")
    trial = make_trial(two_bar(), cfg)
    gap = next(s for s in trial.scenario.terrain.sections if s.y0 < -1 and s.x1 - s.x0 > 1.1)
    for b in trial.bodies:
        b.position += ((gap.x0 + gap.x1) / 2, 0.5)
    trial._energy_floor = trial.mechanical_energy()
    result = trial.run()
    assert result.valid and result.reason == "fell"


def test_a_machine_that_gets_nowhere_is_stopped_early():
    cfg = small_config()
    cfg.challenge.duration, cfg.challenge.patience = 6.0, 1.0
    result = make_trial(two_bar(), cfg).run()
    assert result.reason == "stuck" and result.time == pytest.approx(1.0, abs=0.1)
    cfg.challenge.patience = 0.0
    assert make_trial(two_bar(), cfg).run().time == pytest.approx(6.0)


@pytest.mark.parametrize("name", [w.challenge for w in WORLDS if w.settings])
def test_the_demanding_worlds_can_be_evolved_in(name):
    cfg = demanding(name)
    assert endless(cfg)
    a, b = Evolution(cfg), Evolution(cfg)
    a.run(3)
    b.run(3)
    assert [h["best_fitness"] for h in a.history] == [h["best_fitness"] for h in b.history]
    assert a.history[-1]["invalid_rate"] < 0.2
    assert max(len(i.genome.bodies) for i in a.population) <= cfg.body.max_genes


def test_random_machines_obey_physics_with_many_parts_and_a_load():
    cfg = ExperimentConfig()
    enter(cfg, "wild")
    cfg.body.initial_bodies, cfg.challenge.duration = (12, 20), 5.0
    cfg.body.length, cfg.body.width, cfg.body.load = (0.08, 0.40), (0.02, 0.06), 0.5    # 20 usual bars are too heavy
    results = [make_trial(valid_genome(s, cfg), cfg).run() for s in range(40)]
    assert sum(r.valid for r in results) >= 38
    assert max(r.components for r in results) >= 16
    assert len(make_challenge(cfg).scenarios()) == 25


def test_habits_are_counted_from_the_outside():
    cfg = small_config()
    trial = make_trial(two_bar(), cfg)
    habits = Habits(trial)
    while not trial.done:
        trial.step()
        habits.watch()
        if trial.steps == 240:                               # throw it 0.2 m up: v^2 / 2g
            for b in trial.bodies:
                b.velocity = (0, (2 * 9.81 * 0.2) ** 0.5)
            trial.cfg.physics.energy_tolerance = 100.0       # the throw comes from outside
    assert habits.jumps == 1 and habits.highest == pytest.approx(0.2, abs=0.03)
    assert habits.feet == 1                                  # one bar besides the first
    assert 0.1 < habits.airborne < 0.4 and habits.lifted == pytest.approx(habits.airborne)
    assert make_trial(two_bar(), small_config()).run() == make_trial(two_bar(), small_config()).run()


def test_watching_a_machine_does_not_change_what_it_does():
    cfg = demanding("wild")
    for seed in range(5):
        plain, watched = (make_trial(valid_genome(seed, cfg), cfg) for _ in range(2))
        habits = Habits(watched)
        while not watched.done:
            watched.step()
            habits.watch()
        assert watched.result() == plain.run()


@pytest.mark.parametrize("file", sorted(EXAMPLES.glob("*.json.gz")), ids=lambda p: p.stem)
def test_an_evolution_keeps_the_rules_it_was_saved_with(file):
    """Those saved before the demanding worlds existed must not get their rules."""
    evo = checkpoints.load(file)
    c = evo.cfg
    if not endless(c):
        assert (c.body.load, c.energy.ground_drain, c.challenge.patience, c.body.muscles) == (0, 0, 0, False)
    best = evo.champion()
    again = make_trial(best.genome, c).run()
    first = next(i for i in evo.population if i.id == best.id).evaluation.main
    assert again.displacement == pytest.approx(first.displacement, rel=1e-6)


def test_the_ground_for_jumping_is_almost_level():
    t = uneven(1)
    heights = [t.height(x / 50) for x in range(-450, 451)]
    assert 0.005 < max(heights) <= 0.01 and min(heights) >= 0
    assert t.sections == uneven(1).sections != uneven(2).sections
    assert all(a.x1 == pytest.approx(b.x0) and a.y1 == pytest.approx(b.y0)
               for a, b in zip(t.sections, t.sections[1:]))
    cfg = ExperimentConfig()
    enter(cfg, "leap")
    assert len({s.offset for s in make_challenge(cfg).scenarios()[:5]}) == 5


def test_only_a_real_jump_counts_as_height():
    cfg = demanding("leap")
    upright = two_bar(angle=1.5, stiffness=3.0)                # stands tall, then may topple
    for genome in (two_bar(), upright):
        assert make_trial(genome, cfg).run().displacement < 0.005
    trial = make_trial(two_bar(), cfg)
    while trial.settling:
        trial.step()
    trial.step()
    for b in trial.bodies:
        b.velocity = (0, (2 * 9.81 * 0.3) ** 0.5)               # thrown 0.3 m up from outside
    trial._energy_floor = trial.mechanical_energy()
    assert trial.run().displacement == pytest.approx(0.3, abs=0.03)


def test_verify_says_how_far_a_machine_gets_where_no_goal_can_be_reached(tmp_path, capsys, monkeypatch):
    from mechgenesis.__main__ import main
    for world, unit in (("canyons", " m"), ("leap", " cm")):
        cfg = small_config()
        enter(cfg, world)
        evo = Evolution(cfg)
        evo.advance()
        path = checkpoints.save(evo, tmp_path / f"{world}.json.gz")
        monkeypatch.setattr("sys.argv", ["mechgenesis", "verify", str(path)])
        main()
        said = capsys.readouterr().out.splitlines()[-1]
        assert "from 20 unseen starts" in said and said.endswith(unit) and "solved" not in said
