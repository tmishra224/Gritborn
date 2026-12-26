"""Shaking ground.

Seen from the ground, an earthquake pushes everything on it with the same acceleration at the same moment. So
it is modelled as a gravity that sways, and the ground itself stays still.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from ..core.randomness import stream

GROWTH = 0.15                    # g more with every second. 0.035 did not hinder a steady walker at all


@dataclass(frozen=True)
class Quake:
    """Two sideways and two upright waves: rad/s each, negative for one that starts the other way."""
    waves: tuple[float, ...]

    def sway(self, t: float) -> tuple[float, float]:
        """Acceleration after `t` seconds, sideways and up, as shares of gravity. It grows without end.

        Every wave starts from rest. Otherwise the ground would not only shake but travel, and carry machines
        along that do nothing.
        """
        a, b, c, d = (math.sin(w * t) for w in self.waves)
        strength = GROWTH * t
        return strength * (a + b) / 1.5, 0.4 * strength * (c + d) / 1.5


def quake(seed: int, where: float) -> Quake:
    """A different one for every start, so that no machine can learn one by heart."""
    rng = stream(seed, f"quake {where:.4f}")
    return Quake(tuple(float(rng.choice([-1, 1])) * 2 * math.pi * float(rng.uniform(0.5, 3.0)) for _ in range(4)))
