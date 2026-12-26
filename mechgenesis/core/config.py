"""Experiment configuration. Every tunable constant of the universe lives here (SI units)."""
from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field, fields, is_dataclass, replace
from pathlib import Path
from typing import Any

#: Permitted materials: name -> density (kg/m^3).
MATERIALS: dict[str, float] = {
    "wood": 600.0, "polymer": 1100.0, "composite": 1600.0, "aluminium": 2700.0,
}


@dataclass
class PhysicsConfig:
    gravity: float = 9.81
    friction: float = 0.6
    timestep: float = 1 / 240
    solver_iterations: int = 20
    joint_damping: float = 0.01      # N m s/rad, bearing loss in every joint
    muscle_give: float = 0.35        # rad a muscle yields under its full torque
    muscle_damping: float = 0.02     # s, damping of a muscle relative to its stiffness
    settle_time: float = 1.5         # s, unpowered; displacement is measured after it
    check_interval: int = 12         # steps between numerical-integrity checks
    sense_rate: float = 60.0         # Hz, how often sensors are read
    sensor_reach: float = 0.5        # m, range sensors see no further
    max_body_speed: float = 25.0     # m/s, above this the trial is invalid
    max_joint_error: float = 0.05    # m, anchor separation counted as a broken joint
    max_penetration: float = 0.05    # m, into the ground
    energy_tolerance: float = 1.0    # J of unexplained mechanical energy gain allowed


@dataclass
class BodyLimits:
    length: tuple[float, float] = (0.08, 0.80)
    width: tuple[float, float] = (0.03, 0.20)
    thickness: tuple[float, float] = (0.02, 0.06)   # out of plane, affects mass only
    max_bodies: int = 12
    initial_bodies: tuple[int, int] = (2, 5)
    max_total_mass: float = 5.0      # kg, the load not included
    load: float = 0.0                # kg fixed to the first body, to be carried everywhere
    max_genes: int = 24              # bodies in the genome, silent ones included
    max_torque: float = 2.0
    max_joint_speed: float = 10.0
    frequency: tuple[float, float] = (0.1, 4.0)
    max_stiffness: float = 3.0       # N m/rad
    motor_probability: float = 0.7   # for newly generated joints
    muscles: bool = False            # motors are elastic and hold a pose, instead of only pushing
    sensors: bool = False            # may genomes carry sensors and reflexes?
    max_reflexes: int = 12
    initial_reflexes: tuple[int, int] = (0, 2)


@dataclass
class EnergyConfig:
    budget: float = 100.0
    idle_power: float = 0.5
    motor_efficiency: float = 0.8
    sensor_power: float = 0.02       # W for each sensor in use
    ground_drain: float = 0.0        # W lost while the first body touches the ground
    terminate_when_exhausted: bool = False


@dataclass
class ChallengeConfig:
    name: str = "locomotion"         # see CHALLENGES
    target_distance: float = 10.0
    duration: float = 30.0
    difficulty: float = 0.5          # obstacles only, 0..1
    terrain_seed: int = 1
    environments: int = 1            # trials per organism; >1 varies friction and terrain
    friction_spread: float = 0.25    # relative friction variation across environments
    starts: int = 5                  # obstacles only: start positions a leader must be tested from
    start_spread: float = 0.10       # m, starts cover +/- this distance
    proof_starts: int = 20           # obstacles only: further starts the best machine must pass
    patience: float = 0.0            # s to get `stride` further before a trial ends; 0 = unlimited
    stride: float = 0.05             # m


@dataclass
class FitnessConfig:
    """Weights between machines that reach the goal. They judge what a machine does, never what it is."""
    task: float = 0.60
    energy: float = 0.15
    mass: float = 0.0                # 0.10 until 2026-12-25; weight has its price in energy
    time: float = 0.10
    complexity: float = 0.0          # 0.05 until 2026-12-25; it pushed towards simple bodies
    robustness: float = 0.0


@dataclass
class EvolutionConfig:
    population: int = 100
    generations: int = 500
    selection: str = "tournament"    # "tournament" | "rank" | "proportionate"
    tournament_size: int = 3
    elite_fraction: float = 0.05
    tested_fraction: float = 0.20    # top share of a generation that must be tested from every start
    # Measured as the quickest over all worlds, and no world clearly needs its own (log, 2026-12-25). Before that: 2 and 1.
    mutation_mean: float = 4.0       # Poisson mean of mutations per offspring
    mutation_scale: float = 2.0      # multiplies the size of every parametric mutation
    # Bold, then fine: from this generation on, both are halved. It went further than staying bold (log, 2026-12-25).
    fine_from: int = 20              # 0: never
    mutation_retries: int = 8
    lean: bool = True                # parts are lost more easily than gained, so none stays without a use
    mode: str = "evolution"          # see MODES
    diversity: str = "none"          # see DIVERSITY
    species_threshold: float = 0.25  # genetic distance that separates species
    mutation_weights: dict[str, float] = field(default_factory=lambda: {
        "dimensions": 0.27, "material": 0.03, "controller": 0.25, "actuator": 0.13,
        "component": 0.15, "attachment": 0.08, "duplication": 0.07, "expression": 0.02,
        "reflex": 0.20,              # only when body.sensors is on
    })

    def at(self, generation: int) -> "EvolutionConfig":
        """The settings that breed this generation. Only its number counts, never how well it goes."""
        if not self.fine_from or generation < self.fine_from:
            return self
        return replace(self, mutation_mean=self.mutation_mean / 2, mutation_scale=self.mutation_scale / 2)


#: Experimental conditions; each names the mutation operators it switches off.
MODES: dict[str, tuple[str, ...]] = {
    "evolution": (),
    "random": (),   # no inheritance at all: every organism is a fresh random genome
    "fixed_topology": ("component", "duplication", "attachment", "expression"),
    "no_controller": ("controller", "reflex"),
}


#: Kinds of world (challenges/base.py), in the order of core/worlds.py.
CHALLENGES = ("locomotion", "obstacles", "plain", "canyons", "boulders", "wild", "mountain", "caves", "quake",
              "leap")


#: How variety is protected when parents are chosen (evolution/diversity.py).
DIVERSITY = ("none", "species", "niches")


@dataclass
class ExperimentConfig:
    name: str = "genesis"
    seed: int = 1
    physics: PhysicsConfig = field(default_factory=PhysicsConfig)
    body: BodyLimits = field(default_factory=BodyLimits)
    energy: EnergyConfig = field(default_factory=EnergyConfig)
    challenge: ChallengeConfig = field(default_factory=ChallengeConfig)
    fitness: FitnessConfig = field(default_factory=FitnessConfig)
    evolution: EvolutionConfig = field(default_factory=EvolutionConfig)

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        """Raise ValueError on settings that cannot describe a runnable experiment."""
        wrong = _wrong_numbers(self)         # first, because the checks below compare numbers
        if wrong:
            raise ValueError(f"not a usable number: {', '.join(wrong)}")
        e, p, c = self.evolution, self.physics, self.challenge
        checks = [
            # The name becomes a folder; a shared checkpoint must not choose where we write.
            (re.fullmatch(r"\w[\w .-]*", self.name) is not None,
             "name may use only letters, digits, spaces, dots, dashes and underscores"),
            (e.population >= 2, "population must be at least 2"),
            (e.mode in MODES, f"mode must be one of {list(MODES)}"),
            (e.diversity in DIVERSITY, f"diversity must be one of {list(DIVERSITY)}"),
            (e.species_threshold > 0, "species_threshold must be positive"),
            (e.selection in ("tournament", "rank", "proportionate"), "unknown selection method"),
            (e.tournament_size >= 1, "tournament_size must be at least 1"),
            (c.starts >= 1 and 0 <= c.start_spread < 1, "starts must be >= 1, start_spread in [0, 1)"),
            (c.proof_starts >= 0, "proof_starts must not be negative"),
            (0 < e.tested_fraction <= 1, "tested_fraction must be in (0, 1]"),
            (0 <= e.elite_fraction < 1, "elite_fraction must be in [0, 1)"),
            (e.mutation_mean >= 0, "mutation_mean must not be negative"),
            (e.fine_from >= 0, "fine_from must not be negative"),
            (all(w >= 0 for w in e.mutation_weights.values()), "mutation weights must be >= 0"),
            (0 < p.timestep <= 1 / 60, "timestep must be in (0, 1/60]"),
            (p.friction >= 0, "friction must not be negative"),
            (p.muscle_give > 0 and p.muscle_damping >= 0, "muscle_give must be positive"),
            (c.name in CHALLENGES, f"challenge must be one of {list(CHALLENGES)}"),
            (c.patience >= 0 and c.stride > 0, "patience must be >= 0 and stride > 0"),
            (0 <= self.body.load <= 100, "load must be between 0 and 100 kg"),
            (self.energy.ground_drain >= 0, "ground_drain must not be negative"),
            (0 < c.target_distance <= 1000, "target_distance must be between 0 and 1000 m"),
            (0 < c.duration <= 3600, "duration must be between 0 and 3600 s"),
            (c.environments >= 1, "environments must be at least 1"),
            (0 < self.energy.motor_efficiency <= 1, "motor_efficiency must be in (0, 1]"),
        ]
        problems = [message for ok, message in checks if not ok]
        if problems:
            raise ValueError("; ".join(problems))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ExperimentConfig":
        return _build(cls, data)

    @classmethod
    def load(cls, path: str | Path) -> "ExperimentConfig":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    def copy(self) -> "ExperimentConfig":
        return self.from_dict(self.to_dict())


def _wrong_numbers(settings: Any, prefix: str = "") -> list[str]:
    """Settings that are infinite, not a number, or not whole where a whole number belongs."""
    wrong = []
    for f in fields(settings):
        value, path = getattr(settings, f.name), prefix + f.name
        if is_dataclass(value):
            wrong += _wrong_numbers(value, path + ".")
            continue
        kind = {"int": int, "float": (int, float)}.get(f.type)       # annotations are kept as text
        values = value if isinstance(value, tuple) else value.values() if isinstance(value, dict) else [value]
        if (kind and not isinstance(value, kind)
                or any(isinstance(v, float) and not math.isfinite(v) for v in values)):
            wrong.append(path)
    return wrong


def _build(cls: type, data: dict[str, Any]) -> Any:
    """Rebuild nested dataclasses, rejecting unknown keys so typos are not ignored."""
    default = cls()
    known = {f.name for f in fields(cls)}
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"unknown {cls.__name__} settings: {sorted(unknown)}")
    kwargs = {}
    for key, value in data.items():
        current = getattr(default, key)
        if is_dataclass(current):
            value = _build(type(current), value)
        elif isinstance(current, tuple):
            value = tuple(value)
        elif isinstance(current, dict):
            value = dict(value)
        kwargs[key] = value
    return cls(**kwargs)
