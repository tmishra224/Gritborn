"""Blind, bounded mutation operators.

Operators see only the genome, the limits and a random stream. None has access to the challenge
or to fitness. Each returns a description of the change, or None when it does not apply.
"""
from __future__ import annotations

import math
from dataclasses import replace
from typing import Callable

import numpy as np

from ..core.config import MATERIALS, MODES, BodyLimits, EvolutionConfig
from .genome import (DRIVES, GAIN, JOINT_SENSORS, Genome, IdAllocator, random_anchor, random_body,
                     random_joint, random_reflex)
from .validation import is_valid

Rng = np.random.Generator

#: Share of structural changes that add parts. It must not be one half: a body cannot go below two parts, so
#: chance alone would then make bodies grow. At a third they stay as small as they start unless selection keeps
#: what was added. So a part lasts only if it is worth having (tests/test_genetics.py measures this).
ADDING = 1 / 3


def _scale(rng: Rng, value: float, bounds: tuple[float, float], sigma: float) -> float:
    return float(np.clip(value * math.exp(rng.normal(0, sigma)), *bounds))


def _shift(rng: Rng, value: float, bounds: tuple[float, float], sigma: float) -> float:
    return float(np.clip(value + rng.normal(0, sigma), *bounds))


def _wrap(angle: float) -> float:
    return float((angle + math.pi) % (2 * math.pi) - math.pi)


def _pick(rng: Rng, items):
    items = list(items)
    return items[int(rng.integers(len(items)))] if items else None


def dimensions(g: Genome, rng: Rng, ids: IdAllocator, lim: BodyLimits, s: float) -> str | None:
    b = _pick(rng, g.bodies.values())
    name = _pick(rng, ("length", "width", "thickness"))
    old = getattr(b, name)
    setattr(b, name, _scale(rng, old, getattr(lim, name), 0.25 * s))
    return f"body {b.id} {name} {old:.3f} -> {getattr(b, name):.3f} m"


def material(g: Genome, rng: Rng, ids: IdAllocator, lim: BodyLimits, s: float) -> str | None:
    b = _pick(rng, g.bodies.values())
    old, b.material = b.material, _pick(rng, [m for m in MATERIALS if m != b.material])
    return f"body {b.id} material {old} -> {b.material}"


def controller(g: Genome, rng: Rng, ids: IdAllocator, lim: BodyLimits, s: float) -> str | None:
    j = _pick(rng, [j for j in g.joints.values() if j.motor])
    if j is None:
        return None
    name = _pick(rng, ("amplitude", "frequency", "phase"))
    old = getattr(j, name)
    if name == "amplitude":
        j.amplitude = _shift(rng, old, (0, 1), 0.2 * s)
    elif name == "frequency":
        j.frequency = _scale(rng, old, lim.frequency, 0.3 * s)
    else:
        j.phase = _wrap(old + rng.normal(0, 0.6 * s))
    return f"joint {j.id} {name} {old:.2f} -> {getattr(j, name):.2f}"


def actuator(g: Genome, rng: Rng, ids: IdAllocator, lim: BodyLimits, s: float) -> str | None:
    j = _pick(rng, g.joints.values())
    if j is None:
        return None
    name = _pick(rng, ("max_torque", "max_speed", "stiffness", "motor"))
    old = getattr(j, name)
    if name == "motor":
        j.motor = not j.motor
        return f"joint {j.id} motor {'added' if j.motor else 'removed'}"
    top = {"max_torque": lim.max_torque, "max_speed": lim.max_joint_speed,
           "stiffness": lim.max_stiffness}[name]
    setattr(j, name, _shift(rng, old, (0, top), 0.15 * top * s))
    return f"joint {j.id} {name} {old:.2f} -> {getattr(j, name):.2f}"


def component(g: Genome, rng: Rng, ids: IdAllocator, lim: BodyLimits, s: float) -> str | None:
    """Add a part, or delete one with everything below it. Before `lean`."""
    if rng.random() < 0.5:
        return _grow(g, rng, ids, lim)
    return _cut(g, _pick(rng, g.joints.values()))


def leaf(g: Genome, rng: Rng, ids: IdAllocator, lim: BodyLimits, s: float) -> str | None:
    """Add a part, or delete one at the end of a limb."""
    if rng.random() < ADDING:
        return _grow(g, rng, ids, lim)
    inner = {j.parent for j in g.joints.values()}
    return _cut(g, _pick(rng, [j for j in g.joints.values() if j.child not in inner]))


def branch(g: Genome, rng: Rng, ids: IdAllocator, lim: BodyLimits, s: float) -> str | None:
    """Copy a whole limb, or delete one."""
    if rng.random() < ADDING:
        return duplication(g, rng, ids, lim, s)
    return _cut(g, _pick(rng, g.joints.values()))


def _grow(g: Genome, rng: Rng, ids: IdAllocator, lim: BodyLimits) -> str:
    parent = _pick(rng, g.bodies)
    body = random_body(rng, ids, lim)
    joint = random_joint(rng, ids, lim, parent, body.id)
    g.bodies[body.id], g.joints[joint.id] = body, joint
    return f"added body {body.id} on body {parent}"


def _cut(g: Genome, joint) -> str | None:
    """Delete the part this joint holds, and everything below it."""
    if joint is None:
        return None
    lost = set(g.subtree(joint.child))
    g.bodies = {k: b for k, b in g.bodies.items() if k not in lost}
    g.joints = {k: j for k, j in g.joints.items() if j.child not in lost}
    # Wiring to a lost part goes with it.
    g.reflexes = {k: r for k, r in g.reflexes.items()
                  if r.motor in g.joints and (r.site in g.joints or r.site in g.bodies)}
    return f"deleted body {joint.child}" + (f" and {len(lost) - 1} below it" if len(lost) > 1 else "")


def attachment(g: Genome, rng: Rng, ids: IdAllocator, lim: BodyLimits, s: float) -> str | None:
    j = _pick(rng, g.joints.values())
    if j is None:
        return None
    kind = _pick(rng, ("parent_anchor", "child_anchor", "angle", "limits", "reconnect"))
    if kind == "angle":
        old, j.angle = j.angle, _wrap(j.angle + rng.normal(0, 0.5 * s))
        return f"joint {j.id} angle {old:.2f} -> {j.angle:.2f} rad"
    if kind == "limits":
        j.lower = _shift(rng, j.lower, (-math.pi, 0), 0.5 * s)
        j.upper = _shift(rng, j.upper, (0, math.pi), 0.5 * s)
        return f"joint {j.id} limits -> [{j.lower:.2f}, {j.upper:.2f}] rad"
    if kind == "reconnect":
        below = set(g.subtree(j.child))
        old, j.parent = j.parent, _pick(rng, [b for b in g.bodies if b not in below])
        return f"joint {j.id} moved from body {old} to body {j.parent}"
    if rng.random() < 0.3:
        setattr(j, kind, random_anchor(rng))
    else:
        x, y = getattr(j, kind)
        setattr(j, kind, (_shift(rng, x, (-1, 1), 0.3 * s), _shift(rng, y, (-1, 1), 0.3 * s)))
    return f"joint {j.id} {kind.replace('_', ' ')} moved"


def duplication(g: Genome, rng: Rng, ids: IdAllocator, lim: BodyLimits, s: float) -> str | None:
    source = _pick(rng, g.joints.values())
    if source is None:
        return None
    bodies = g.subtree(source.child)
    new_id = {b: ids() for b in bodies}
    inner = [j for j in g.joints.values() if j.child in new_id]
    host = _pick(rng, g.bodies)
    for b in bodies:
        g.bodies[new_id[b]] = replace(g.bodies[b], id=new_id[b], origin=b)
    for j in inner:
        copy = replace(j, id=ids(), child=new_id[j.child], origin=j.id,
                       parent=new_id.get(j.parent, host))
        if j is source:
            copy.parent, copy.parent_anchor = host, random_anchor(rng)
        g.joints[copy.id] = copy
        new_id[j.id] = copy.id
    # Reflexes driving a copied motor are copied too, sensing the copied part where there is one.
    for r in [r for r in g.reflexes.values() if r.motor in new_id]:
        twin = replace(r, id=ids(), motor=new_id[r.motor], site=new_id.get(r.site, r.site),
                       origin=r.id)
        g.reflexes[twin.id] = twin
    return f"duplicated body {source.child} (+{len(bodies)}) onto body {host}"


def expression(g: Genome, rng: Rng, ids: IdAllocator, lim: BodyLimits, s: float) -> str | None:
    j = _pick(rng, g.joints.values())
    if j is None:
        return None
    j.enabled = not j.enabled
    return f"joint {j.id} {'expressed' if j.enabled else 'silenced'}"


def reflex(g: Genome, rng: Rng, ids: IdAllocator, lim: BodyLimits, s: float) -> str | None:
    """Add, remove, rewire or adjust one sensor-to-motor connection."""
    roll = rng.random()
    if roll < 0.3 or not g.reflexes:
        new = random_reflex(rng, ids, g)
        if new is None:
            return None
        g.reflexes[new.id] = new
        return f"added reflex {new.id}: {new.kind} of {new.site} to motor {new.motor} {new.drive}"
    r = _pick(rng, g.reflexes.values())
    if roll < 0.45:
        del g.reflexes[r.id]
        return f"deleted reflex {r.id} ({r.kind} to motor {r.motor})"
    name = _pick(rng, ("weight", "gain", "threshold", "aim", "spot", "site", "drive"))
    if name == "site":
        r.site = _pick(rng, g.joints if r.kind in JOINT_SENSORS else g.bodies)
        return f"reflex {r.id} now senses {r.site}"
    if name == "drive":
        r.drive = _pick(rng, [d for d in DRIVES if d != r.drive])
        return f"reflex {r.id} now drives {r.drive}"
    if name == "spot":
        r.spot = (_shift(rng, r.spot[0], (-1, 1), 0.3 * s), _shift(rng, r.spot[1], (-1, 1), 0.3 * s))
        return f"reflex {r.id} sensor moved"
    old = getattr(r, name)
    if name == "gain":
        r.gain = _scale(rng, old, GAIN, 0.4 * s)
    elif name == "aim":
        r.aim = _wrap(old + rng.normal(0, 0.4 * s))
    else:
        setattr(r, name, _shift(rng, old, (-1, 1), 0.25 * s))
    return f"reflex {r.id} {name} {old:.2f} -> {getattr(r, name):.2f}"


OPERATORS: dict[str, Callable[..., str | None]] = {f.__name__: f for f in (
    dimensions, material, controller, actuator, component, attachment, duplication, expression,
    reflex)}

#: What two of them do under `EvolutionConfig.lean`. Copying used to be balanced by nothing, and bodies grew from
#: 2.5 to 7.8 parts in 60 generations without any selection.
LEAN = {"component": leaf, "duplication": branch}


def mutate(parent: Genome, rng: Rng, ids: IdAllocator, lim: BodyLimits,
           cfg: EvolutionConfig) -> tuple[Genome, list[tuple[str, str]]]:
    """Copy `parent` and apply Poisson-many mutations, each one transactional.

    A mutation giving an invalid genome is discarded and redrawn up to `mutation_retries` times,
    then given up. Returns the offspring and its (operator, description) list.
    """
    off = MODES[cfg.mode] + (() if lim.sensors else ("reflex",))
    names = [n for n, w in cfg.mutation_weights.items() if w > 0 and n not in off]
    operators = OPERATORS | LEAN if cfg.lean else OPERATORS
    genome, log = parent.copy(), []
    if not names:
        return genome, log
    weights = np.array([cfg.mutation_weights[n] for n in names])
    weights = weights / weights.sum()
    for _ in range(int(rng.poisson(cfg.mutation_mean))):
        for _ in range(cfg.mutation_retries):
            name = str(rng.choice(names, p=weights))
            trial = genome.copy()
            text = operators[name](trial, rng, ids, lim, cfg.mutation_scale)
            if text is not None and is_valid(trial, lim):
                genome = trial
                log.append((name, text))
                break
    return genome, log
