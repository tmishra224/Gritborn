"""Development engine: genome -> phenotype. A pure function of the genome."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

from ..genetics.genome import BodyGene, Genome, JointGene, ReflexGene


@dataclass(frozen=True)
class Part:
    gene: BodyGene
    x: float
    y: float
    angle: float
    mass: float
    inertia: float

    def corners(self) -> list[tuple[float, float]]:
        c, s = math.cos(self.angle), math.sin(self.angle)
        a, b = self.gene.length / 2, self.gene.width / 2
        return [(self.x + c * u - s * v, self.y + s * u + c * v)
                for u, v in ((-a, -b), (a, -b), (a, b), (-a, b))]


@dataclass(frozen=True)
class Link:
    gene: JointGene
    parent: int                      # indices into Phenotype.parts
    child: int
    parent_local: tuple[float, float]
    child_local: tuple[float, float]


@dataclass(frozen=True)
class Wire:
    gene: ReflexGene
    motor: int                       # index into Phenotype.links
    site: int                        # index into links or parts, depending on the sensor


@dataclass(frozen=True)
class Phenotype:
    parts: list[Part]
    links: list[Link]
    wires: list[Wire]

    @property
    def mass(self) -> float:
        return sum(p.mass for p in self.parts)

    @property
    def motors(self) -> int:
        return sum(link.gene.motor for link in self.links)

    @property
    def reach(self) -> float:
        """Horizontal extent of the machine as built."""
        xs = [x for p in self.parts for x, _ in p.corners()]
        return max(xs) - min(xs)


def _part(gene: BodyGene, x: float, y: float, angle: float, load: float = 0.0) -> Part:
    m = gene.mass + load             # a load is spread over the body that carries it
    return Part(gene, x, y, angle, m, m * (gene.length ** 2 + gene.width ** 2) / 12)


def develop(genome: Genome, load: float = 0.0) -> Phenotype:
    """Build expressed genes outward from the root, resting on y = 0, centred on x = 0.

    `load` kilograms are fixed to the first body.
    """
    order, joints = genome.expressed()
    index = {b: i for i, b in enumerate(order)}
    parts = [_part(genome.bodies[genome.root], 0.0, 0.0, 0.0, load)]
    links = []
    for j in joints:
        p, gene = parts[index[j.parent]], genome.bodies[j.child]
        pl = (j.parent_anchor[0] * p.gene.length / 2, j.parent_anchor[1] * p.gene.width / 2)
        cl = (j.child_anchor[0] * gene.length / 2, j.child_anchor[1] * gene.width / 2)
        c, s = math.cos(p.angle), math.sin(p.angle)
        ax, ay = p.x + c * pl[0] - s * pl[1], p.y + s * pl[0] + c * pl[1]
        angle = p.angle + j.angle
        c, s = math.cos(angle), math.sin(angle)
        parts.append(_part(gene, ax - (c * cl[0] - s * cl[1]), ay - (s * cl[0] + c * cl[1]), angle))
        links.append(Link(j, index[j.parent], index[j.child], pl, cl))
    mass = sum(p.mass for p in parts)
    dx = -sum(p.x * p.mass for p in parts) / mass
    dy = 0.005 - min(y for p in parts for _, y in p.corners())
    index |= {j.id: i for i, j in enumerate(joints)}      # ids are unique across gene types
    wires = [Wire(r, index[r.motor], index[r.site]) for r in genome.active_reflexes()]
    return Phenotype([replace(p, x=p.x + dx, y=p.y + dy) for p in parts], links, wires)
