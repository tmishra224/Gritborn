"""Engineering error vector and feasibility-first fitness.

Fitness bands, higher is better:
    invalid       INVALID (-2)
    unsuccessful  progress, clipped to [-1, 1)
    successful    1 + (1 - J), i.e. in [1, 2]

A stationary machine therefore scores 0 however little energy it spends, and energy and time matter only between
machines that solve the task. Mass and the number of parts (complexity) count only in evolutions from before 2026-12-25.
"""
from __future__ import annotations

from dataclasses import asdict

from ..core.config import ExperimentConfig
from ..physics.world import TrialResult

INVALID = -2.0


def error_vector(r: TrialResult, cfg: ExperimentConfig, spread: float = 0.0) -> dict[str, float]:
    """Errors normalised to [0, 1] by the budget or limit that applies to each."""
    def unit(v: float) -> float:
        return min(1.0, max(0.0, v))
    return {
        "task": 0.0 if r.success else unit(1 - r.progress),
        "energy": unit(r.energy_used / cfg.energy.budget),
        "mass": unit(r.mass / cfg.body.max_total_mass),
        "time": unit(r.time / cfg.challenge.duration),
        "complexity": unit(r.components / cfg.body.max_bodies),
        "robustness": unit(spread),
    }


def objective(errors: dict[str, float], cfg: ExperimentConfig) -> float:
    """Weighted mean error J in [0, 1]; lower is better."""
    weights = asdict(cfg.fitness)
    total = sum(weights.values())
    return sum(weights[k] * errors[k] for k in errors) / total if total else 0.0


def fitness(r: TrialResult, cfg: ExperimentConfig, spread: float = 0.0) -> float:
    if not r.valid:
        return INVALID
    if r.success:
        return 2.0 - objective(error_vector(r, cfg, spread), cfg)
    return min(0.999999, max(-1.0, r.progress))
