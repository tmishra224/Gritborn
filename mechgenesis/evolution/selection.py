"""Parent selection. Each function returns the index of one parent."""
from __future__ import annotations

import numpy as np

from ..core.config import EvolutionConfig


def tournament(fit: np.ndarray, rng: np.random.Generator, cfg: EvolutionConfig) -> int:
    entrants = rng.integers(len(fit), size=cfg.tournament_size)
    return int(entrants[np.argmax(fit[entrants])])


def rank(fit: np.ndarray, rng: np.random.Generator, cfg: EvolutionConfig) -> int:
    """Linear ranking: the best is about twice as likely as the median."""
    weights = np.empty(len(fit))
    weights[np.argsort(fit, kind="stable")] = np.arange(1, len(fit) + 1)
    return int(rng.choice(len(fit), p=weights / weights.sum()))


def proportionate(fit: np.ndarray, rng: np.random.Generator, cfg: EvolutionConfig) -> int:
    weights = np.maximum(fit, 0.0) + 1e-3     # the floor keeps selection defined at zero fitness
    return int(rng.choice(len(fit), p=weights / weights.sum()))


SELECTORS = {"tournament": tournament, "rank": rank, "proportionate": proportionate}
