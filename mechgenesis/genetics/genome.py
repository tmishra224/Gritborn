"""The heritable blueprint: a rooted tree of body genes (nodes) and joint genes (edges)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
from typing import Any

import numpy as np

from ..core.config import MATERIALS, BodyLimits

SCHEMA_VERSION = 2               # 2 added reflexes; version 1 genomes still load

#: Sensor kinds. The first two sit on a joint, the rest on a body.
JOINT_SENSORS = ("angle", "speed")
BODY_SENSORS = ("tilt", "contact", "range", "battery")
SENSORS = JOINT_SENSORS + BODY_SENSORS
DRIVES = ("torque", "rhythm")
GAIN = (0.5, 20.0)


@dataclass
class BodyGene:
    """Structural chromosome: one rectangular rigid body."""
    id: int
    length: float
    width: float
    thickness: float
    material: str
    origin: int | None = None        # gene this one was duplicated from

    @property
    def mass(self) -> float:
        return self.length * self.width * self.thickness * MATERIALS[self.material]


@dataclass
class JointGene:
    """Joint, actuation and controller chromosomes: one revolute joint, optionally motorised.

    Anchors are fractions of the half-extents of each body, in [-1, 1].
    """
    id: int
    parent: int
    child: int
    parent_anchor: tuple[float, float]
    child_anchor: tuple[float, float]
    angle: float                     # rest angle of child relative to parent, rad
    lower: float                     # limits relative to the rest angle, rad
    upper: float
    stiffness: float
    motor: bool
    max_torque: float
    max_speed: float
    amplitude: float                 # fraction of max_torque commanded at the peak
    frequency: float
    phase: float
    enabled: bool = True             # a disabled joint silences its whole subtree
    origin: int | None = None


@dataclass
class ReflexGene:
    """Neural chromosome: one sensor wired to one motor.

    The signal is weight * tanh(gain * (reading - threshold)). It either adds to the motor's torque
    command or speeds up and slows down its rhythm. What a signal is good for is left to evolution.
    """
    id: int
    motor: int                       # joint whose motor is driven
    kind: str                        # one of SENSORS
    site: int                        # joint or body that carries the sensor
    spot: tuple[float, float]        # position on the body, as for joint anchors
    aim: float                       # direction relative to the body (tilt and range), rad
    drive: str                       # one of DRIVES
    weight: float                    # in [-1, 1]
    gain: float
    threshold: float
    origin: int | None = None


@dataclass
class Genome:
    root: int
    bodies: dict[int, BodyGene] = field(default_factory=dict)
    joints: dict[int, JointGene] = field(default_factory=dict)
    reflexes: dict[int, ReflexGene] = field(default_factory=dict)

    def copy(self) -> "Genome":
        return Genome(self.root, {k: replace(b) for k, b in self.bodies.items()},
                      {k: replace(j) for k, j in self.joints.items()},
                      {k: replace(r) for k, r in self.reflexes.items()})

    def children(self, body: int) -> list[JointGene]:
        return [j for j in self.joints.values() if j.parent == body]

    def subtree(self, body: int) -> list[int]:
        """Body ids at and below `body`, parents first, silent genes included."""
        order = [body]
        for b in order:
            order.extend(j.child for j in self.children(b))
        return order

    def expressed(self) -> tuple[list[int], list[JointGene]]:
        """Bodies and joints that development will build, parents first."""
        bodies, joints = [self.root], []
        for b in bodies:
            for j in self.children(b):
                if j.enabled:
                    joints.append(j)
                    bodies.append(j.child)
        return bodies, joints

    def active_reflexes(self) -> list[ReflexGene]:
        """Reflexes whose motor and sensor site are both built."""
        bodies, joints = self.expressed()
        sites, built = set(bodies), {j.id: j for j in joints}
        return [r for r in self.reflexes.values()
                if r.motor in built and built[r.motor].motor and (r.site in sites or r.site in built)]

    def to_dict(self) -> dict[str, Any]:
        return {"schema": SCHEMA_VERSION, "root": self.root,
                "bodies": [asdict(b) for b in self.bodies.values()],
                "joints": [asdict(j) for j in self.joints.values()],
                "reflexes": [asdict(r) for r in self.reflexes.values()]}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Genome":
        if d.get("schema") not in (1, SCHEMA_VERSION):
            raise ValueError(f"unsupported genome schema {d.get('schema')!r}")
        joints = {}
        for j in d["joints"]:
            j = {**j, "parent_anchor": tuple(j["parent_anchor"]),
                 "child_anchor": tuple(j["child_anchor"])}
            joints[j["id"]] = JointGene(**j)
        reflexes = {r["id"]: ReflexGene(**{**r, "spot": tuple(r["spot"])})
                    for r in d.get("reflexes", [])}
        return cls(d["root"], {b["id"]: BodyGene(**b) for b in d["bodies"]}, joints, reflexes)


class IdAllocator:
    """Issues persistent identifiers, unique within an experiment."""

    def __init__(self, next_id: int = 1) -> None:
        self.next_id = next_id

    def __call__(self) -> int:
        self.next_id += 1
        return self.next_id - 1


def random_body(rng: np.random.Generator, ids: IdAllocator, lim: BodyLimits) -> BodyGene:
    # Upper half of the range is left for evolution to reach; five full-size bodies
    # would nearly always break the mass limit.
    def draw(bounds: tuple[float, float]) -> float:
        lo, hi = bounds
        return float(rng.uniform(lo, lo + 0.5 * (hi - lo)))
    return BodyGene(ids(), draw(lim.length), draw(lim.width), draw(lim.thickness),
                    str(rng.choice(list(MATERIALS))))


def random_anchor(rng: np.random.Generator) -> tuple[float, float]:
    """A uniformly random point on the edge of a normalised rectangle."""
    a, side = float(rng.uniform(-1, 1)), int(rng.integers(4))
    return [(a, 1.0), (a, -1.0), (1.0, a), (-1.0, a)][side]


def random_joint(rng: np.random.Generator, ids: IdAllocator, lim: BodyLimits,
                 parent: int, child: int) -> JointGene:
    return JointGene(
        id=ids(), parent=parent, child=child,
        parent_anchor=random_anchor(rng), child_anchor=random_anchor(rng),
        angle=float(rng.uniform(-np.pi, np.pi)),
        lower=float(rng.uniform(-np.pi, 0)), upper=float(rng.uniform(0, np.pi)),
        stiffness=float(rng.uniform(0, lim.max_stiffness)) if rng.random() < 0.5 else 0.0,
        motor=bool(rng.random() < lim.motor_probability),
        max_torque=float(rng.uniform(0.1, 1.0) * lim.max_torque),
        max_speed=float(rng.uniform(0.1, 1.0) * lim.max_joint_speed),
        amplitude=float(rng.uniform(0, 1)),
        frequency=float(np.exp(rng.uniform(*np.log(lim.frequency)))),
        phase=float(rng.uniform(-np.pi, np.pi)))


def random_reflex(rng: np.random.Generator, ids: IdAllocator, genome: Genome) -> ReflexGene | None:
    """Any sensor anywhere on any motor, or None if there is no motor."""
    motors = [j.id for j in genome.joints.values() if j.motor]
    if not motors:
        return None
    kind = str(rng.choice(SENSORS))
    sites = list(genome.joints if kind in JOINT_SENSORS else genome.bodies)
    return ReflexGene(
        id=ids(), motor=int(rng.choice(motors)), kind=kind, site=int(rng.choice(sites)),
        spot=random_anchor(rng), aim=float(rng.uniform(-np.pi, np.pi)),
        drive=str(rng.choice(DRIVES)), weight=float(rng.uniform(-1, 1)),
        gain=float(np.exp(rng.uniform(*np.log(GAIN)))), threshold=float(rng.uniform(-1, 1)))


def random_genome(rng: np.random.Generator, ids: IdAllocator, lim: BodyLimits) -> Genome:
    """A random connected tree. The caller validates it."""
    first = random_body(rng, ids, lim)
    g = Genome(first.id, {first.id: first})
    lo, hi = lim.initial_bodies
    for _ in range(int(rng.integers(lo, hi + 1)) - 1):
        parent = int(rng.choice(list(g.bodies)))
        body = random_body(rng, ids, lim)
        joint = random_joint(rng, ids, lim, parent, body.id)
        g.bodies[body.id], g.joints[joint.id] = body, joint
    if lim.sensors:
        for _ in range(int(rng.integers(lim.initial_reflexes[0], lim.initial_reflexes[1] + 1))):
            reflex = random_reflex(rng, ids, g)
            if reflex:
                g.reflexes[reflex.id] = reflex
    return g


def genetic_distance(a: Genome, b: Genome) -> float:
    """Distance in [0, 1]: share of unmatched genes plus parameter differences in shared ones.

    Genes are aligned by persistent id, so this measures divergence since common ancestry.
    """
    sa = set(a.bodies) | set(a.joints) | set(a.reflexes)
    sb = set(b.bodies) | set(b.joints) | set(b.reflexes)
    shared = sa & sb
    unmatched = 1 - len(shared) / len(sa | sb)
    if not shared:
        return 1.0
    total = 0.0
    for i in shared:
        if i in a.bodies:
            x, y = a.bodies[i], b.bodies[i]
            total += (_rel(x.length, y.length) + _rel(x.width, y.width)
                      + _rel(x.thickness, y.thickness) + (x.material != y.material)) / 4
        elif i in a.reflexes:
            r, s = a.reflexes[i], b.reflexes[i]
            total += (abs(r.weight - s.weight) / 2 + _rel(r.gain, s.gain)
                      + abs(r.threshold - s.threshold) / 2 + (r.kind != s.kind)
                      + (r.drive != s.drive) + abs(np.sin((r.aim - s.aim) / 2))) / 6
        else:
            p, q = a.joints[i], b.joints[i]
            total += (_rel(p.max_torque, q.max_torque) + _rel(p.frequency, q.frequency)
                      + abs(p.amplitude - q.amplitude) + (p.motor != q.motor)
                      + abs(np.sin((p.phase - q.phase) / 2))
                      + abs(np.sin((p.angle - q.angle) / 2))) / 6
    return float(0.5 * unmatched + 0.5 * total / len(shared))


def _rel(x: float, y: float) -> float:
    return abs(x - y) / max(abs(x), abs(y), 1e-9)
