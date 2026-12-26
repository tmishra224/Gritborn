"""Evaluate genomes, in-process or across worker processes."""
from __future__ import annotations

import multiprocessing
import os
import sys
import threading
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from typing import Any

from ..challenges.base import make_challenge
from ..core.config import ExperimentConfig
from ..core.randomness import stream
from ..genetics.genome import Genome
from ..physics.world import Trial, TrialResult
from .fitness import INVALID, fitness


@dataclass
class Evaluation:
    """Fitness over all trials run so far.

    `complete` once every normal start has been tried, `proven` once every proof start has been too.
    """
    fitness: float
    trials: list[TrialResult]
    complete: bool = True
    proven: bool = True

    @property
    def main(self) -> TrialResult:
        return self.trials[0]

    @property
    def spread(self) -> float:
        p = [t.progress for t in self.trials]
        return max(p) - min(p)

    @property
    def success(self) -> bool:
        return self.complete and all(t.success for t in self.trials)

    @property
    def passed(self) -> int:
        return sum(t.success for t in self.trials)

    @property
    def displacement(self) -> float:
        return sum(t.displacement for t in self.trials) / len(self.trials)

    @property
    def energy(self) -> float:
        return sum(t.energy_used for t in self.trials) / len(self.trials)

    def to_dict(self) -> dict[str, Any]:
        return {"fitness": self.fitness, "complete": self.complete, "proven": self.proven,
                "trials": [t.to_dict() for t in self.trials]}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Evaluation":
        return cls(d["fitness"], [TrialResult(**t) for t in d["trials"]],
                   d.get("complete", True), d.get("proven", True))


def evaluate(genome: Genome, cfg: ExperimentConfig, timestep: float | None = None,
             first: Evaluation | None = None, quick: bool = False) -> Evaluation:
    """Test a genome from every normal start, or with `quick` from the first start only.

    Pass an earlier quick result as `first` to run just the trials it lacks.
    """
    trials = list(first.trials) if first else []
    end = cfg.challenge.environments * (1 if quick else len(make_challenge(cfg).offsets()))
    return judge(trials + run_trials(genome, cfg, len(trials), end, timestep), cfg)


def run_trials(genome: Genome, cfg: ExperimentConfig, start: int, end: int,
               timestep: float | None = None) -> list[TrialResult]:
    challenge = make_challenge(cfg)
    return [Trial(genome, cfg, challenge, s, timestep).run()
            for s in challenge.scenarios()[start:end]]


def judge(trials: list[TrialResult], cfg: ExperimentConfig) -> Evaluation:
    """Score a machine on the trials it has had so far, in scenario order."""
    challenge, n = make_challenge(cfg), cfg.challenge.environments
    normal = n * len(challenge.offsets())
    result = Evaluation(INVALID, trials, complete=len(trials) >= normal,
                        proven=len(trials) >= normal + n * len(challenge.proof_offsets()))
    if all(t.valid for t in trials):      # must obey physics every time
        scores = [fitness(t, cfg, result.spread) for t in trials]
        if not all(t.success for t in trials):
            # Only a machine that never fails may enter the solved band (>= 1).
            scores = [min(s, 1.0) for s in scores]
        result.fitness = sum(scores) / len(scores)
    return result


def unseen_starts(genome: Genome, cfg: ExperimentConfig, count: int = 20) -> list[list[TrialResult]]:
    """Trials from random starts that evolution never used: for each start, one per environment.

    Every second start also uses half the timestep.
    """
    challenge, rng = make_challenge(cfg), stream(cfg.seed, "unseen starts")
    reach = 1.5 * cfg.challenge.start_spread
    return [[Trial(genome, cfg, challenge, s, cfg.physics.timestep / (1 + k % 2)).run()
             for s in challenge.scenarios([float(rng.uniform(-reach, reach))])] for k in range(count)]


def reliability(genome: Genome, cfg: ExperimentConfig, count: int = 20) -> float:
    """Share of unseen starts from which the machine solves the task in every environment."""
    return sum(all(t.success for t in trials) for trials in unseen_starts(genome, cfg, count)) / count


def _trials_job(args: tuple[Genome, ExperimentConfig, int, int]) -> list[TrialResult]:
    return run_trials(*args)


def default_workers() -> int:
    """Two thirds of the CPU threads: about 95% of peak speed, and the machine stays usable."""
    return max(1, (os.cpu_count() or 1) * 2 // 3)


def begin_worker() -> None:
    """Every worker starts with this. It works only while nothing else needs the processor, so that the window stays
    smooth, and it ends when the program that started it is gone, even if that crashed and could not say so."""
    if sys.platform == "win32":
        import ctypes
        kernel = ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetPriorityClass(ctypes.c_void_p(kernel.GetCurrentProcess()), 0x4000)      # below normal
    else:
        os.nice(5)

    def wait() -> None:
        multiprocessing.parent_process().join()
        os._exit(1)
    threading.Thread(target=wait, daemon=True).start()


class Evaluator:
    """Order-preserving batch evaluation. `workers=1` runs in-process.

    With more, no trial ever runs in the program itself, whose window would have to wait for it.
    """

    def __init__(self, workers: int | None = None) -> None:
        self.workers = workers or default_workers()
        self._pool: ProcessPoolExecutor | None = None

    def __call__(self, genomes: list[Genome], cfg: ExperimentConfig,
                 firsts: list[Evaluation] | None = None) -> list[Evaluation]:
        """Quick tests, or the remaining trials when earlier results `firsts` are given."""
        n = cfg.challenge.environments
        end = n * (len(make_challenge(cfg).offsets()) if firsts else 1)
        return self._extend(genomes, cfg, firsts or [None] * len(genomes), end)

    def prove(self, genome: Genome, cfg: ExperimentConfig, first: Evaluation) -> Evaluation:
        """Run the proof starts of one machine."""
        return self._extend([genome], cfg, [first], len(make_challenge(cfg).scenarios()))[0]

    def _extend(self, genomes: list[Genome], cfg: ExperimentConfig, firsts: list[Evaluation | None],
                end: int) -> list[Evaluation]:
        """Give each machine the trials it lacks up to `end`. The workers share them, so that they finish together."""
        done = [list(f.trials) if f else [] for f in firsts]
        jobs = [(g, cfg, i, i + 1) for g, trials in zip(genomes, done) for i in range(len(trials), end)]
        parts = map(_trials_job, jobs) if self.workers == 1 else self._processes().map(_trials_job, jobs)
        for trials in done:
            for _ in range(len(trials), end):
                trials += next(parts)
        return [judge(trials, cfg) for trials in done]

    def _processes(self) -> ProcessPoolExecutor:
        if self._pool is None:
            self._pool = ProcessPoolExecutor(self.workers, initializer=begin_worker)
        return self._pool

    def close(self) -> None:
        if self._pool is not None:
            self._pool.shutdown(cancel_futures=True)
            self._pool = None

    def __enter__(self) -> "Evaluator":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
