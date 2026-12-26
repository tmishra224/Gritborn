"""Genome validation. Invalid genomes are rejected, never repaired."""
from __future__ import annotations

import math
from dataclasses import astuple

from ..core.config import MATERIALS, BodyLimits
from .genome import DRIVES, GAIN, JOINT_SENSORS, SENSORS, Genome


def genome_errors(g: Genome, lim: BodyLimits) -> list[str]:
    """All reasons this genome cannot be built; empty when valid."""
    errors: list[str] = []
    if g.root not in g.bodies:
        return ["root body is missing"]
    if len({*g.bodies, *g.joints, *g.reflexes}) < len(g.bodies) + len(g.joints) + len(g.reflexes):
        errors.append("two genes share an id")
    if len(g.bodies) > lim.max_genes:
        errors.append("too many genes")

    children = [j.child for j in g.joints.values()]
    if any(j.parent not in g.bodies or j.child not in g.bodies for j in g.joints.values()):
        return errors + ["joint refers to a missing body"]
    if len(set(children)) != len(children) or g.root in children:
        return errors + ["morphology is not a rooted tree"]
    if len(g.subtree(g.root)) != len(g.bodies):
        return errors + ["morphology is not connected"]

    for gene in [*g.bodies.values(), *g.joints.values(), *g.reflexes.values()]:
        if any(isinstance(v, float) and not math.isfinite(v) for v in astuple(gene)):
            return errors + ["non-finite parameter"]

    def outside(value: float, bounds: tuple[float, float]) -> bool:
        return not bounds[0] - 1e-12 <= value <= bounds[1] + 1e-12

    for b in g.bodies.values():
        if b.material not in MATERIALS:
            return errors + [f"unknown material {b.material}"]
        if (outside(b.length, lim.length) or outside(b.width, lim.width)
                or outside(b.thickness, lim.thickness)):
            errors.append(f"body {b.id} dimensions out of range")
    for j in g.joints.values():
        if any(abs(c) > 1 + 1e-12 for c in (*j.parent_anchor, *j.child_anchor)):
            errors.append(f"joint {j.id} anchor lies outside its body")
        if outside(j.lower, (-math.pi, 0)) or outside(j.upper, (0, math.pi)):
            errors.append(f"joint {j.id} limits out of range")
        if (outside(j.max_torque, (0, lim.max_torque))
                or outside(j.max_speed, (0, lim.max_joint_speed))
                or outside(j.amplitude, (0, 1)) or outside(j.frequency, lim.frequency)
                or outside(j.stiffness, (0, lim.max_stiffness))):
            errors.append(f"joint {j.id} actuator out of range")

    if len(g.reflexes) > lim.max_reflexes:
        errors.append("too many reflexes")
    for r in g.reflexes.values():
        if r.kind not in SENSORS or r.drive not in DRIVES:
            return errors + [f"reflex {r.id} has an unknown kind"]
        if r.motor not in g.joints or r.site not in (
                g.joints if r.kind in JOINT_SENSORS else g.bodies):
            errors.append(f"reflex {r.id} refers to a missing part")
        if (outside(r.weight, (-1, 1)) or outside(r.threshold, (-1, 1)) or outside(r.gain, GAIN)
                or any(abs(c) > 1 + 1e-12 for c in r.spot)):
            errors.append(f"reflex {r.id} out of range")

    built, _ = g.expressed()
    if not 2 <= len(built) <= lim.max_bodies:
        errors.append(f"{len(built)} expressed bodies, allowed 2 to {lim.max_bodies}")
    if sum(g.bodies[b].mass for b in built) > lim.max_total_mass:
        errors.append("total mass exceeds the limit")
    return errors


def is_valid(g: Genome, lim: BodyLimits) -> bool:
    return not genome_errors(g, lim)
