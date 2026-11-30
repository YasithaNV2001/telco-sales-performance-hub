"""Small helpers shared by every table: random streams, dates and IDs."""

from __future__ import annotations

import zlib
from collections.abc import Mapping
from typing import Any

import numpy as np

from generator.config import SEED


def stream(name: str) -> np.random.Generator:
    """Return the random stream for one part of the simulation.

    Each part draws from its own stream derived from the global seed, so
    changing how one table is simulated never shifts the numbers drawn for
    another, and every run with the same seed is identical.
    """
    return np.random.default_rng([SEED, zlib.crc32(name.encode("utf-8"))])


def random_dates(rng: np.random.Generator, start: Any, end: Any, size: int) -> np.ndarray:
    """Uniform random dates from `start` to `end` inclusive.

    `start` and `end` may be single dates or arrays of dates (one per draw).
    """
    start_days = np.asarray(start, dtype="datetime64[D]")
    end_days = np.asarray(end, dtype="datetime64[D]")
    span = (end_days - start_days).astype(np.int64) + 1
    offsets = (rng.random(size) * span).astype(np.int64)
    return start_days + offsets


def weighted_choice(rng: np.random.Generator, shares: Mapping[Any, float], size: int) -> np.ndarray:
    """Draw `size` labels with probabilities proportional to `shares`."""
    labels = list(shares)
    weights = np.array(list(shares.values()), dtype=float)
    return rng.choice(labels, size=size, p=weights / weights.sum())


def format_ids(prefix: str, first: int, count: int, width: int) -> np.ndarray:
    """Sequential IDs with a prefix and zero-padding, e.g. C00001, C00002."""
    return np.array([f"{prefix}{number:0{width}d}" for number in range(first, first + count)])
