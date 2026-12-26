"""Stateless random streams.

Each stream is derived from (seed, purpose, generation, index), so results do not depend on
worker count or evaluation order, and a checkpoint need not store generator state.
"""
import zlib

import numpy as np


def stream(seed: int, purpose: str, *keys: int) -> np.random.Generator:
    return np.random.default_rng([seed, zlib.crc32(purpose.encode()), *keys])
