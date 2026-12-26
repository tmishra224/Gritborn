"""Challenge interface. A challenge supplies scenarios and judges a trial's measurements.

The physics and evolution engines know nothing about any particular challenge.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from ..core.config import ExperimentConfig
from ..environments.quake import Quake, quake
from ..environments.terrain import Terrain, caves, flat, growing, mountain, obstacles, uneven


@dataclass(frozen=True)
class Scenario:
    """One environment in which an organism is tried."""
    terrain: Terrain
    gravity: float
    friction: float
    offset: float = 0.0              # m, where the machine starts
    finer: int = 1                   # divides the timestep
    quake: Quake | None = None


class Challenge:
    """Move the whole machine's centre of mass `target_distance` along +x."""
    title = "001 Locomotion"
    vertical = False                 # measured in height jumped instead of distance travelled
    #: Timestep divisors, dealt out to the starts in turn. A machine tested at two of them cannot live off
    #: the errors of one.
    precision: tuple[int, ...] = (1,)

    def __init__(self, cfg: ExperimentConfig) -> None:
        self.cfg = cfg
        self.target = cfg.challenge.target_distance
        self.duration = cfg.challenge.duration

    def terrain(self, index: int) -> Terrain:
        return flat()

    def offsets(self) -> list[float]:
        """Start positions, the central one first. Level ground is the same everywhere."""
        return [0.0]

    def proof_offsets(self) -> list[float]:
        """Further starts that the best machine must pass before it counts as having solved the task."""
        return []

    def quake(self, offset: float) -> Quake | None:
        """How the ground shakes for a machine that starts at `offset`, if it does."""
        return None

    def scenarios(self, offsets: list[float] | None = None) -> list[Scenario]:
        """Every environment from the first start, then every environment from the next.

        Without `offsets`: the normal starts, followed by the proof starts.
        """
        c, p = self.cfg.challenge, self.cfg.physics
        n = c.environments
        out = []
        for i in range(n):
            offset = 0.0 if n == 1 else c.friction_spread * (2 * i / (n - 1) - 1)
            out.append(Scenario(self.terrain(i), p.gravity, p.friction * (1 + offset)))
        starts = offsets or self.offsets() + self.proof_offsets()
        fine = (1,) if offsets else self.precision       # who names the starts also names the timestep
        return [replace(s, offset=x, finer=fine[k % len(fine)], quake=self.quake(x))
                for k, x in enumerate(starts) for s in out]

    def progress(self, displacement: float) -> float:
        """Task progress; 1 means solved, negative means travelled the wrong way."""
        return displacement / self.target


class ObstacleChallenge(Challenge):
    title = "002 Obstacle traversal"

    def terrain(self, index: int) -> Terrain:
        c = self.cfg.challenge
        return obstacles(c.terrain_seed + index, c.difficulty, c.target_distance)

    def offsets(self) -> list[float]:
        """Evenly spaced starts, so that a machine cannot rely on where its foot happens to land."""
        n, spread = self.cfg.challenge.starts, self.cfg.challenge.start_spread
        if n == 1:
            return [0.0]
        return sorted((spread * (2 * i / (n - 1) - 1) for i in range(n)), key=lambda x: (abs(x), x))

    def proof_offsets(self) -> list[float]:
        """The middles of equal slices of the same stretch, so none repeats a normal start."""
        n, spread = self.cfg.challenge.proof_starts, self.cfg.challenge.start_spread
        return [spread * ((2 * i + 1) / n - 1) for i in range(n)]


class GrowingChallenge(ObstacleChallenge):
    """Get as far as possible along a course whose obstacles never stop growing."""
    kinds: tuple[str, ...] = ("gap", "rubble")
    title, precision = "The wild", (1, 2)

    def terrain(self, index: int) -> Terrain:
        c = self.cfg.challenge
        return growing(c.terrain_seed + index, c.target_distance, self.kinds)


class CanyonChallenge(GrowingChallenge):
    title, kinds = "Canyons", ("gap",)


class BoulderChallenge(GrowingChallenge):
    title, kinds = "Boulders", ("rubble",)


class PlainChallenge(ObstacleChallenge):
    """Get as far as possible where nothing is in the way: what the other worlds are compared with."""
    title, precision = "Open plain", (1, 2)

    def terrain(self, index: int) -> Terrain:
        return uneven(self.cfg.challenge.terrain_seed + index, self.cfg.challenge.target_distance)


class MountainChallenge(PlainChallenge):
    title = "Mountain"

    def terrain(self, index: int) -> Terrain:
        return mountain(self.cfg.challenge.terrain_seed + index, self.cfg.challenge.target_distance)


class CaveChallenge(PlainChallenge):
    title = "Caves"

    def terrain(self, index: int) -> Terrain:
        return caves(self.cfg.challenge.terrain_seed + index, self.cfg.challenge.target_distance)


class QuakeChallenge(PlainChallenge):
    title = "Earthquake"

    def quake(self, offset: float) -> Quake:
        return quake(self.cfg.challenge.terrain_seed, offset)


class LeapChallenge(ObstacleChallenge):
    """Jump as high as possible: all parts off the ground at the same moment."""
    title, vertical, precision = "High jump", True, (1, 2)

    def terrain(self, index: int) -> Terrain:
        return uneven(self.cfg.challenge.terrain_seed + index)


CHALLENGES: dict[str, type[Challenge]] = {
    "locomotion": Challenge, "obstacles": ObstacleChallenge, "canyons": CanyonChallenge,
    "boulders": BoulderChallenge, "wild": GrowingChallenge, "leap": LeapChallenge, "plain": PlainChallenge,
    "mountain": MountainChallenge, "caves": CaveChallenge, "quake": QuakeChallenge,
}


def make_challenge(cfg: ExperimentConfig) -> Challenge:
    return CHALLENGES[cfg.challenge.name](cfg)
