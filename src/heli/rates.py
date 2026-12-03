"""Exposure-based rates with exact Poisson confidence intervals.

rate = events / hours x 100,000.

Exact (Garwood, 1936) 95% interval for a Poisson count n:
    lower = chi2.ppf(alpha/2, 2n) / 2          (0 when n = 0)
    upper = chi2.ppf(1 - alpha/2, 2n + 2) / 2
Dividing both ends by the hours (x 100,000) gives the interval for the rate. "Exact" means it
is built from the Poisson distribution itself rather than a normal approximation, so it
stays valid for small counts (e.g. 7 fatal accidents) where n +/- 1.96*sqrt(n) breaks down.
This interval treats the hours as known; `mc_rate_interval` below adds the survey error.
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


# --------------------------------------------------------------------------------------
# Denominator (survey) uncertainty: Monte Carlo
# --------------------------------------------------------------------------------------
# The Garwood interval above can be written with Gamma distributions:
#     lower = 2.5th percentile of Gamma(shape = n)
#     upper = 97.5th percentile of Gamma(shape = n + 1)
# (that is the same chi-square formula, since chi2(2k)/2 = Gamma(k)). So the Monte Carlo
# keeps exactly this construction and only adds one thing: the hours are no longer fixed.
# Each draw takes hours ~ Normal(estimate, SE) truncated at > 0 and divides the Gamma draws
# by it. With SE = 0 the result is the Garwood interval again (up to simulation noise),
# so any widening is caused by the survey error alone. That makes the two intervals
# directly comparable, which is the point of the exercise.

N_DRAWS = 10_000


def draw_hours(hours: float, se: float, size: int, rng: np.random.Generator) -> np.ndarray:
    """Hours ~ Normal(hours, se) truncated to > 0. se = 0 or missing returns fixed hours."""
    if not se or np.isnan(se) or se <= 0:
        return np.full(size, float(hours))
    a = (0.0 - hours) / se  # lower truncation point in standard units
    return stats.truncnorm.rvs(a, np.inf, loc=hours, scale=se, size=size, random_state=rng)


def mc_rate_interval(
    n: float,
    hours: float,
    se_hours: float,
    n_draws: int = N_DRAWS,
    seed: int | None = None,
    alpha: float = 0.05,
    per: int = PER,
) -> tuple[float, float]:
    """Rate interval with both Poisson and survey (hours) uncertainty, by simulation.

    Returns (lower, upper) per `per` hours. Reproducible: the same seed gives the same
    numbers. Lower and upper use Gamma(n) and Gamma(n + 1) count draws (the Garwood pair),
    each divided by the same simulated hours.
    """
    from heli.config import SEED

    rng = np.random.default_rng(SEED if seed is None else seed)
    h = draw_hours(hours, se_hours, n_draws, rng)
    g_low = rng.gamma(n, size=n_draws) if n > 0 else np.zeros(n_draws)
    g_high = rng.gamma(n + 1, size=n_draws)
    lower = np.quantile(g_low / h, alpha / 2) * per
    upper = np.quantile(g_high / h, 1 - alpha / 2) * per
    return float(lower), float(upper)
