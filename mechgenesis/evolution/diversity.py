"""Diversity protection: speciation by genetic distance, and an archive of mechanical niches.

Neither method sees anything but genomes and measured fitness, and neither changes how many
organisms are evaluated, so comparisons with plain selection use equal budgets.
"""
from __future__ import annotations

import numpy as np

from ..core.config import EvolutionConfig
from ..genetics.genome import Genome, genetic_distance
from .selection import SELECTORS

#: Fitness floor when species share offspring, so that no species has zero chance.
FLOOR = 0.01


def cluster(genomes: list[Genome], threshold: float) -> list[list[int]]:
    """Group genomes into species; returns lists of indices.

    Each genome joins the first species whose first member is within `threshold`, else founds a
    new one. Pass genomes best first, so the best member represents its species.
    """
    species: list[list[int]] = []
    for i, genome in enumerate(genomes):
        for members in species:
            if genetic_distance(genomes[members[0]], genome) < threshold:
                members.append(i)
                break
        else:
            species.append([i])
    return species


def species_parent(fit: np.ndarray, species: list[list[int]], rng: np.random.Generator,
                   cfg: EvolutionConfig) -> int:
    """Pick a species by its mean fitness, then a parent within it.

    A species gains nothing by being numerous, so one successful line cannot crowd out others.
    """
    share = np.array([np.maximum(fit[m], 0.0).mean() + FLOOR for m in species])
    members = np.array(species[int(rng.choice(len(species), p=share / share.sum()))])
    return int(members[SELECTORS[cfg.selection](fit[members], rng, cfg)])


def species_elites(species: list[list[int]], count: int) -> list[int]:
    """Champions of the best species first, then the best of the rest."""
    champions = [m[0] for m in species][:count]
    others = sorted(i for m in species for i in m if i not in champions)
    return champions + others[:count - len(champions)]


def niche(genome: Genome) -> tuple[int, int, int]:
    """Mechanical description: bodies, motors, and mass to the kilogram below."""
    bodies, joints = genome.expressed()
    mass = sum(genome.bodies[b].mass for b in bodies)
    return len(bodies), sum(j.motor for j in joints), int(mass)
