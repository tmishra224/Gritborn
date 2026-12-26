"""Ready-made worlds: a kind of ground together with the rules that suit it.

A world changes only what surrounds a machine and what it may be built from. It says nothing about what
a machine should look like or how it should move.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .config import ExperimentConfig

#: The rules of every demanding world, the calm plain included, so that a difference between two worlds can only
#: come from the hardship. None of them may favour a complex body: size, strength and battery are those of the
#: gentle worlds, and machines start with two or three parts. The limit on parts is out of the way in both
#: directions. The course is too long to finish, so that only the distance counts, for simple and complex alike.
SHARED: dict[str, Any] = {
    "body.initial_bodies": (2, 3), "body.max_bodies": 20, "body.max_genes": 40, "body.muscles": True,
    "challenge.target_distance": 60.0, "challenge.patience": 3.0, "challenge.stride": 0.15,
    "challenge.duration": 12.0,
    "physics.timestep": 1 / 480,     # half the usual, so that small legs can have firm muscles
}


@dataclass(frozen=True)
class World:
    challenge: str                   # one of config.CHALLENGES
    title: str
    note: str
    settings: dict[str, Any] = field(default_factory=dict)      # "section.name" -> value


WORLDS: tuple[World, ...] = (
    World("locomotion", "Flat ground", "A good place to start"),
    World("obstacles", "Obstacle course", "Slopes, small steps and gaps"),
    World("plain", "Open plain", "No hardship", SHARED),
    World("canyons", "Canyons", "Ever wider gaps", SHARED),
    World("boulders", "Boulders", "Ever taller blocks", SHARED),
    World("wild", "The wild", "Both together", SHARED),
    World("mountain", "Mountain", "Ever steeper", SHARED),
    World("caves", "Caves", "An ever lower roof", SHARED),
    World("quake", "Earthquake", "Shakes ever harder", SHARED),
    World("leap", "High jump", "Only height counts", SHARED | {
        "challenge.target_distance": 2.0, "challenge.duration": 10.0, "challenge.stride": 0.02,
        "physics.timestep": 1 / 240}),      # firmer muscles made no better jumpers, only slower evolution
)


def enter(cfg: ExperimentConfig, challenge: str) -> None:
    """Move `cfg` to the world with this challenge: undo the rules of the one it leaves, then set the new ones.

    Everything else stays as it was chosen.
    """
    old, new = (next(w for w in WORLDS if w.challenge == name) for name in (cfg.challenge.name, challenge))
    normal = ExperimentConfig()
    for path in {**old.settings, **new.settings}:
        section, name = path.split(".")
        setattr(getattr(cfg, section), name, new.settings.get(path, getattr(getattr(normal, section), name)))
    cfg.challenge.name = challenge


def endless(cfg: ExperimentConfig) -> bool:
    """Whether the goal is out of reach on purpose, so that how far a machine gets is what matters."""
    return cfg.challenge.name not in ("locomotion", "obstacles")


def measure(cfg: ExperimentConfig) -> str:
    return "height" if cfg.challenge.name == "leap" else "distance"


def amount(cfg: ExperimentConfig, metres: float) -> str:
    """What a machine achieved, as people would say it."""
    metres = max(0.0, metres)
    return f"{100 * metres:.0f} cm" if cfg.challenge.name == "leap" else f"{metres:.1f} m"
