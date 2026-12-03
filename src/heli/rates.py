"""Exposure-based rates with exact Poisson confidence intervals.

rate = events / hours x 100,000.

Exact (Garwood, 1936) 95% interval for a Poisson count n:
    lower = chi2.ppf(alpha/2, 2n) / 2          (0 when n = 0)
    upper = chi2.ppf(1 - alpha/2, 2n + 2) / 2
Dividing both ends by the hours (x 100,000) gives the interval for the rate. "Exact" means it
is built from the Poisson distribution itself rather than a normal approximation, so it
stays valid for small counts (e.g. 7 fatal accidents) where n +/- 1.96*sqrt(n) breaks down.
This interval treats the hours as known; denominator (survey) uncertainty is added in Phase 3.
"""

from __future__ import annotations

import numpy as np
from scipy import stats

PER = 100_000


def garwood_ci(n, alpha: float = 0.05) -> tuple[np.ndarray, np.ndarray]:
    """Exact Poisson CI for counts n (scalar or array). Returns (lower, upper) counts."""
    n = np.asarray(n, dtype=float)
    lower = np.where(n > 0, stats.chi2.ppf(alpha / 2, 2 * n) / 2, 0.0)
    upper = stats.chi2.ppf(1 - alpha / 2, 2 * n + 2) / 2
    return lower, upper


def rate_with_ci(n, hours, alpha: float = 0.05, per: int = PER):
    """(rate, lower, upper) per `per` hours, exact Poisson CI, hours treated as fixed."""
    n = np.asarray(n, dtype=float)
    hours = np.asarray(hours, dtype=float)
    lo, hi = garwood_ci(n, alpha)
    return n / hours * per, lo / hours * per, hi / hours * per
