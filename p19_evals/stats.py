"""Small numbers, honestly: intervals, agreement beyond luck, and doing it twice.

What it is: Wilson intervals, a bootstrap that resamples whole scenarios,
Cohen's kappa, and pass^k.
Why it exists in a voice agent: 20 labelled calls and 100 test calls are few.
A score without an interval invites a decision that the data can't carry.
"""
from __future__ import annotations

import math
from collections import defaultdict

import numpy as np

from p19_evals import SEED

Z_95 = 1.96
BOOTSTRAPS = 2_000


def wilson(hits: int, n: int) -> tuple[float, float]:
    """95% interval for a share."""
    if n == 0:
        return 0.0, 1.0
    p, z2 = hits / n, Z_95 ** 2
    spread = Z_95 * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))
    return max(0.0, (p + z2 / (2 * n) - spread) / (1 + z2 / n)), min(1.0, (p + z2 / (2 * n) + spread) / (1 + z2 / n))


# [S15] Two tries of one scenario are not two independent calls, so whole scenarios are drawn.
def by_scenario(results: list[tuple[str, bool]], draws: int = BOOTSTRAPS, seed: int = SEED) -> tuple[float, float]:
    """95% interval for a pass rate over (scenario, passed) pairs."""
    groups = defaultdict(list)
    for scenario, passed in results:
        groups[scenario].append(passed)
    if not groups:
        return 0.0, 1.0
    hits = np.array([sum(g) for g in groups.values()])
    size = np.array([len(g) for g in groups.values()])
    picks = np.random.default_rng(seed).integers(0, len(hits), (draws, len(hits)))
    low, high = np.percentile(hits[picks].sum(axis=1) / size[picks].sum(axis=1), [2.5, 97.5])
    return float(low), float(high)


# [S12] Agreement beyond luck. Undefined when both raters always say the same single thing.
def kappa(a: list[bool], b: list[bool]) -> float | None:
    """Cohen's kappa for two yes-or-no raters, or None when luck alone explains everything."""
    if len(a) != len(b) or not a:
        raise ValueError("two raters need the same calls, and at least one")
    n = len(a)
    same = sum(x == y for x, y in zip(a, b)) / n
    yes_a, yes_b = sum(a) / n, sum(b) / n
    luck = yes_a * yes_b + (1 - yes_a) * (1 - yes_b)
    return None if luck == 1 else (same - luck) / (1 - luck)


# [S15] One lucky try is not reliability.
def pass_all(results: list[tuple[str, bool]], k: int = 2) -> tuple[int, int]:
    """pass^k: scenarios where the first k tries all passed, out of scenarios tried k times."""
    groups = defaultdict(list)
    for scenario, passed in results:
        groups[scenario].append(passed)
    full = [g[:k] for g in groups.values() if len(g) >= k]
    return sum(all(g) for g in full), len(full)


def percentile(values: list[float], q: float) -> float | None:
    return float(np.percentile(values, q)) if values else None
