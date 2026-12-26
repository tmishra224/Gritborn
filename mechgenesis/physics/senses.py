"""Sensors on a live machine, and the reflexes that connect them to motors.

A sensor may read only what a real one mounted at that spot could: its own joint, its own body, the
ground in front of its beam, or the battery. Nothing exposes the target, the distance travelled or
the course ahead.

Every reading is scaled to about [-1, 1].
"""
from __future__ import annotations

import math
from typing import TYPE_CHECKING

import pymunk
from pymunk._chipmunk_cffi import lib

from ..genetics.genome import ReflexGene

if TYPE_CHECKING:
    from .world import Trial

#: Beams see the ground, not the machine's own bodies (which are in collision group 1).
_GROUND = pymunk.ShapeFilter(group=1)
CONTACT_GAP = 0.005      # m, a corner this close to the ground is touching


class Sense:
    """One reflex: reads its sensor and gives a signal for its motor."""

    def __init__(self, gene: ReflexGene, trial: Trial, site: int) -> None:
        self.gene, self.trial = gene, trial
        self.reading = 0.0
        self._read = getattr(self, f"_{gene.kind}")
        if gene.kind in ("angle", "speed"):
            link = trial.phenotype.links[site]
            self.body = trial.bodies[link.child]
            self._a, self._b = trial.bodies[link.parent]._body, self.body._body
            self._rest, self._hinge = link.gene.angle, link.child_local
        else:
            part = trial.phenotype.parts[site]
            self.body = trial.bodies[site]
            self._b = self.body._body
            self._spot = (gene.spot[0] * part.gene.length / 2, gene.spot[1] * part.gene.width / 2)
            self._corners = [(u * part.gene.length / 2, v * part.gene.width / 2)
                             for u, v in ((1, 1), (1, -1), (-1, 1), (-1, -1))]

    def signal(self) -> float:
        """Take a new reading and return the drive signal, within [-weight, weight]."""
        self.reading = self._read()
        g = self.gene
        return g.weight * math.tanh(g.gain * (self.reading - g.threshold))

    # -- sensors ----------------------------------------------------------------------

    def _angle(self) -> float:
        """Joint angle from rest, in half turns."""
        return (lib.cpBodyGetAngle(self._b) - lib.cpBodyGetAngle(self._a) - self._rest) / math.pi

    def _speed(self) -> float:
        """Joint speed, relative to the fastest motor allowed."""
        w = lib.cpBodyGetAngularVelocity(self._b) - lib.cpBodyGetAngularVelocity(self._a)
        return w / self.trial.cfg.body.max_joint_speed

    def _tilt(self) -> float:
        """Orientation: 1 when the body's `aim` direction points straight up, -1 straight down."""
        return math.sin(lib.cpBodyGetAngle(self._b) + self.gene.aim)

    def _contact(self) -> float:
        """1 while any corner of the body touches the ground, else 0."""
        p, angle = lib.cpBodyGetPosition(self._b), lib.cpBodyGetAngle(self._b)
        c, s, height = math.cos(angle), math.sin(angle), self.trial.scenario.terrain.height
        x, y = p.x, p.y
        for u, v in self._corners:
            if y + s * u + c * v - height(x + c * u - s * v) < CONTACT_GAP:
                return 1.0
        return 0.0

    def _range(self) -> float:
        """Beam along `aim`: 1 with ground at the lens, 0 with none within reach."""
        start, end = self.beam()
        hit = self.trial.space.segment_query_first(start, end, 0.0, _GROUND)
        return 1.0 - hit.alpha if hit else 0.0

    def _battery(self) -> float:
        """Share of the energy budget left."""
        return self.trial.energy_left / self.trial.cfg.energy.budget

    def beam(self) -> tuple[tuple[float, float], tuple[float, float]]:
        """Start and full-reach end of a range sensor's beam, in world coordinates."""
        start = self.body.local_to_world(self._spot)
        angle, reach = self.body.angle + self.gene.aim, self.trial.cfg.physics.sensor_reach
        return start, (start[0] + reach * math.cos(angle), start[1] + reach * math.sin(angle))

    def place(self) -> tuple[float, float]:
        """Where the sensor sits, in world coordinates."""
        g = self.gene
        if g.kind == "range":
            return self.body.local_to_world(self._spot)
        if g.kind in ("angle", "speed"):
            return self.body.local_to_world(self._hinge)
        return self.body.position
