"""Controlled comparison of evolution against baselines at an equal evaluation budget."""
from __future__ import annotations

import json
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import numpy as np

from ..core.config import DIVERSITY, MODES, ExperimentConfig
from ..evolution.engine import Evolution
from ..evolution.evaluation import default_workers, evaluate, begin_worker, reliability

#: Condition name -> (mode, diversity). Plain "evolution" has no diversity protection.
CONDITIONS: dict[str, tuple[str, str]] = {
    **{mode: (mode, "none") for mode in MODES},
    **{d: ("evolution", d) for d in DIVERSITY if d != "none"},
    "one_start": ("evolution", "none"),     # leaders are not retested from other starts
    "five_starts": ("evolution", "none"),   # the best machine gets no proof starts
    "blind": ("evolution", "none"),
    "sensors": ("evolution", "none"),
}


def _run(cfg: ExperimentConfig, condition: str, seed: int, generations: int,
         trials: int | None) -> dict[str, Any]:
    cfg = cfg.copy()
    cfg.seed = seed
    cfg.evolution.mode, cfg.evolution.diversity = CONDITIONS[condition]
    if condition in ("one_start", "five_starts"):
        cfg.challenge.proof_starts = 0
    if condition == "one_start":
        cfg.challenge.starts = 1
    if condition in ("blind", "sensors"):
        cfg.body.sensors = condition == "sensors"
    evo, started = Evolution(cfg), time.perf_counter()
    while evo.trials < trials if trials else evo.generation + 1 < generations:
        evo.advance()
    last = evo.history[-1]
    finer = evaluate(evo.champion().genome, cfg, cfg.physics.timestep / 2)
    return {"condition": condition, "seed": seed, "evaluations": evo.evaluations,
            "generations": len(evo.history), "trials": evo.trials,
            "reliability": reliability(evo.champion().genome, cfg, 100),
            "starts_passed": [last["best_passed"], last["best_starts"]],
            "champion": evo.champion().genome.to_dict(),
            "seconds": time.perf_counter() - started,
            "displacement": last["best_displacement"], "fitness": last["best_fitness"],
            "success": last["best_fitness"] >= 1,
            "displacement_half_step": finer.displacement, "success_half_step": finer.success,
            "diversity": last["diversity"], "species": last["species"],
            "founders": last["founders_alive"],
            "curve": [h["best_fitness"] for h in evo.history]}


def compare(cfg: ExperimentConfig, seeds: list[int], generations: int, workers: int | None = None,
            conditions: list[str] | None = None, out: str | Path | None = None,
            trials: int | None = None) -> dict[str, Any]:
    """Run every condition with every seed, one whole experiment per process.

    Runs last `generations`, or if `trials` is given, until that many physics trials are spent.
    Use `trials` when conditions differ in how often they retest.
    """
    names = conditions or list(CONDITIONS)
    report: dict[str, Any] = {"config": cfg.to_dict(), "generations": generations, "trials": trials,
                              "runs": []}
    with ProcessPoolExecutor(workers or default_workers(), initializer=begin_worker) as pool:
        jobs = [pool.submit(_run, cfg, name, seed, generations, trials) for name in names for seed in seeds]
        for job in as_completed(jobs):
            r = job.result()
            report["runs"].append(r)
            report["runs"].sort(key=lambda r: (names.index(r["condition"]), r["seed"]))
            print(f"{r['condition']:15} seed {r['seed']}: {r['displacement']:6.2f} m, "
                  f"fitness {r['fitness']:.3f}, {r['evaluations']} evaluations", flush=True)
            if out:
                Path(out).parent.mkdir(parents=True, exist_ok=True)
                Path(out).write_text(json.dumps(report, indent=1), encoding="utf-8")
    return report


def summary(report: dict[str, Any]) -> str:
    """Reliability is the share of trials solved from unseen starts; "reliable" means 90% or more."""
    lines = ["| condition | seeds | median best (m) | min - max (m) | solved "
             "| reliable | mean reliability | trials/run |", "|---|---|---|---|---|---|---|---|"]
    for name in dict.fromkeys(r["condition"] for r in report["runs"]):
        runs = [r for r in report["runs"] if r["condition"] == name]
        d = [r["displacement"] for r in runs]
        lines.append(f"| {name} | {len(runs)} | {np.median(d):.2f} | {min(d):.2f} - {max(d):.2f} "
                     f"| {sum(r['success'] for r in runs)}/{len(runs)} "
                     f"| {sum(r['reliability'] >= 0.9 for r in runs)}/{len(runs)} "
                     f"| {np.mean([r['reliability'] for r in runs]):.0%} "
                     f"| {np.median([r['trials'] for r in runs]):.0f} |")
    return "\n".join(lines)
