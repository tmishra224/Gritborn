"""Generational evolution: evaluate, record, select, inherit, mutate."""
from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np

from ..core.config import ExperimentConfig
from ..core.randomness import stream
from ..genetics.genome import Genome, IdAllocator, genetic_distance, random_genome
from ..genetics.lineage import Lineage, Record
from ..genetics.mutation import mutate
from ..genetics.validation import is_valid
from .diversity import cluster, niche, species_elites, species_parent
from .evaluation import INVALID, Evaluation, Evaluator
from .selection import SELECTORS


@dataclass
class Individual:
    id: int
    genome: Genome
    evaluation: Evaluation | None = None

    @property
    def fitness(self) -> float:
        assert self.evaluation is not None, "organism has not been evaluated"
        return self.evaluation.fitness


class Evolution:
    """State of one experiment. `advance()` completes one generation.

    After `advance()`, `population` is the evaluated generation, best first. The next call breeds
    from it. All randomness comes from streams keyed by seed and generation, so equal
    configurations give equal histories regardless of worker count or interruption.
    """

    def __init__(self, cfg: ExperimentConfig, evaluator: Evaluator | None = None) -> None:
        self.cfg = cfg
        self.evaluator = evaluator or Evaluator(1)
        self.generation = -1                     # index of the last evaluated generation
        self.gene_ids = IdAllocator()
        self.organism_ids = IdAllocator()
        self.population: list[Individual] = []
        self.archive: dict[tuple[int, int, int], Individual] = {}   # best of each niche
        self.lineage = Lineage()
        self.history: list[dict[str, Any]] = []  # one dict of statistics per generation
        self.champions: list[int] = []           # best organism id of each generation
        self.extinctions: list[tuple[int, int]] = []   # (generation, founder id)
        self.evaluations = 0                     # organisms tested
        self.trials = 0                          # physics trials run
        self.must_reevaluate = False             # set when the environment is changed

    # -- lifecycle --------------------------------------------------------------------

    def advance(self) -> dict[str, Any]:
        started = time.perf_counter()
        cohort = self._founders() if self.generation < 0 else self._breed()
        # Trials are deterministic, so surviving elites keep their measurements.
        fresh = [i for i in cohort if i.evaluation is None]
        for ind, ev in zip(fresh, self.evaluator([i.genome for i in fresh], self.cfg)):
            ind.evaluation = ev
        self.trials += sum(len(i.evaluation.trials) for i in fresh)
        self._test_leaders(cohort)
        while self._prove_best(cohort):
            self._test_leaders(cohort)       # a failed proof lets others into the top share
        for ind in cohort:
            record = self.lineage.records[ind.id]
            record.fitness, record.displacement = ind.fitness, ind.evaluation.displacement
        self.must_reevaluate = False

        self.generation += 1
        self.evaluations += len(fresh)
        self.population = sorted(cohort, key=lambda i: (-i.fitness, i.id))
        self.champions.append(self.population[0].id)
        self._update_archive()
        self._record_extinctions()
        self.lineage.prune([i.id for i in self._ancestral_pool()] + self.champions)
        stats = self._statistics(len(fresh), time.perf_counter() - started)
        self.history.append(stats)
        return stats

    def _test_leaders(self, cohort: list[Individual]) -> None:
        """Test from every start until the whole top share of the cohort has been.

        One lucky trial can put a machine in the lead but cannot keep it there. A leader that drops
        back is replaced by the next in line, who is then tested too.
        """
        count = max(1, round(self.cfg.evolution.tested_fraction * len(cohort)))
        while True:
            leaders = sorted(cohort, key=lambda i: (-i.fitness, i.id))[:count]
            todo = [i for i in leaders if not i.evaluation.complete and i.fitness > INVALID]
            if not todo:
                return
            before = [i.evaluation for i in todo]
            for ind, ev in zip(todo, self.evaluator([i.genome for i in todo], self.cfg, before)):
                self.trials += len(ev.trials) - len(ind.evaluation.trials)
                ind.evaluation = ev

    def _prove_best(self, cohort: list[Individual]) -> bool:
        """Give the best machine its proof starts if it is about to count as a solution.

        Returns whether a test was needed. A machine that fails drops below 1, so the caller must
        ask again until the best has either passed them all or never reached the solved band.
        """
        best = min(cohort, key=lambda i: (-i.fitness, i.id))
        if best.fitness < 1 or best.evaluation.proven:
            return False
        before = len(best.evaluation.trials)
        best.evaluation = self.evaluator.prove(best.genome, self.cfg, best.evaluation)
        self.trials += len(best.evaluation.trials) - before
        return True

    def run(self, generations: int, callback: Callable[[dict[str, Any]], None] | None = None) -> None:
        for _ in range(generations):
            stats = self.advance()
            if callback:
                callback(stats)

    def champion(self, generation: int = -1) -> Record:
        return self.lineage.records[self.champions[generation]]

    # -- reproduction -----------------------------------------------------------------

    def _random_individual(self, rng: np.random.Generator, born: int) -> Individual:
        for _ in range(10_000):
            genome = random_genome(rng, self.gene_ids, self.cfg.body)
            if is_valid(genome, self.cfg.body):
                ind = Individual(self.organism_ids(), genome)
                self.lineage.add(Record(ind.id, [], born, ind.id, genome=genome))
                return ind
        raise RuntimeError("could not generate a valid random genome; body limits are too tight")

    def preview(self) -> Genome:
        """The first machine generation 0 would contain, without starting the experiment."""
        return Evolution(self.cfg)._random_individual(stream(self.cfg.seed, "founder", 0), 0).genome

    def _founders(self) -> list[Individual]:
        return [self._random_individual(stream(self.cfg.seed, "founder", i), 0)
                for i in range(self.cfg.evolution.population)]

    def _breed(self) -> list[Individual]:
        born = self.generation + 1
        e = self.cfg.evolution.at(born)
        n_elite = min(round(e.elite_fraction * e.population), e.population - 1)
        method = "none" if e.mode == "random" else e.diversity
        pool, survivors = self.population, self.population[:n_elite]
        if method == "species":
            species = cluster([i.genome for i in pool], e.species_threshold)
            survivors = [pool[i] for i in species_elites(species, n_elite)]
        elif method == "niches" and self.archive:
            pool = list(self.archive.values())
            if self.must_reevaluate:
                # Old scores no longer apply. Retest the archive's best, then rebuild it.
                best = sorted(pool, key=lambda i: (-i.fitness, i.id))
                survivors = best[:max(n_elite, e.population // 2)]
                self.archive = {}
        cohort = [Individual(i.id, i.genome, None if self.must_reevaluate else i.evaluation)
                  for i in survivors]
        fit = np.array([i.fitness for i in pool])
        for k in range(len(cohort), e.population):
            rng = stream(self.cfg.seed, "offspring", born, k)
            if e.mode == "random":
                cohort.append(self._random_individual(rng, born))
                continue
            if method == "species":
                chosen = species_parent(fit, species, rng, e)
            elif method == "niches":
                chosen = int(rng.integers(len(pool)))       # every niche breeds equally
            else:
                chosen = SELECTORS[e.selection](fit, rng, e)
            parent = pool[chosen]
            genome, log = mutate(parent.genome, rng, self.gene_ids, self.cfg.body, e)
            child = Individual(self.organism_ids(), genome)
            self.lineage.add(Record(child.id, [parent.id], born,
                                    self.lineage.records[parent.id].founder, log, genome=genome))
            cohort.append(child)
        return cohort

    # -- measurement ------------------------------------------------------------------

    def _update_archive(self) -> None:
        if self.cfg.evolution.diversity != "niches":
            self.archive = {}
            return
        for ind in self.population:
            if ind.fitness > INVALID:
                key = niche(ind.genome)
                if key not in self.archive or ind.fitness > self.archive[key].fitness:
                    self.archive[key] = ind

    def _ancestral_pool(self) -> list[Individual]:
        """Everything that can still have descendants."""
        return self.population + list(self.archive.values())

    def _living_founders(self) -> set[int]:
        return {self.lineage.records[i.id].founder for i in self._ancestral_pool()}

    def _record_extinctions(self) -> None:
        living = self._living_founders()
        gone = {f for _, f in self.extinctions}
        for r in list(self.lineage.records.values()):
            if not r.parents and r.id not in living and r.id not in gone:
                self.extinctions.append((self.generation, r.id))

    def diversity(self, pairs: int = 200) -> float:
        """Mean genetic distance over randomly sampled pairs."""
        rng, n = stream(self.cfg.seed, "diversity", self.generation), len(self.population)
        total = 0.0
        for _ in range(pairs):
            a, b = rng.choice(n, size=2, replace=False)
            total += genetic_distance(self.population[a].genome, self.population[b].genome)
        return total / pairs

    def _statistics(self, evaluated: int, seconds: float) -> dict[str, Any]:
        pop = self.population
        fit = np.array([i.fitness for i in pop])
        best = pop[0].evaluation
        born = [self.lineage.records[i.id] for i in pop
                if self.lineage.records[i.id].born == self.generation]
        return {
            "generation": self.generation,
            "best_fitness": float(fit[0]),
            "mean_fitness": float(fit.mean()),
            "median_fitness": float(np.median(fit)),
            "best_displacement": best.displacement,
            "best_energy": best.energy,
            "best_time": best.main.time,
            "best_mass": best.main.mass,
            "best_components": best.main.components,
            "best_passed": best.passed,
            "best_starts": len(best.trials),
            "success_rate": sum(i.evaluation.success for i in pop) / len(pop),
            "invalid_rate": float((fit <= -2).mean()),
            "diversity": self.diversity(),
            "species": len(cluster([i.genome for i in pop],
                                   self.cfg.evolution.species_threshold)),
            "founders_alive": len(self._living_founders()),
            "components": dict(sorted(Counter(i.evaluation.main.components for i in pop).items())),
            "mutations": dict(Counter(name for r in born for name, _ in r.mutations)),
            "evaluations": self.evaluations,
            "trials": self.trials,
            "seconds": seconds,
            "evaluations_per_second": evaluated / seconds if seconds else 0.0,
        }
