"""Phase 4b: hull and liability measures per 100,000 flight hours (D-017).

An insurer sells two covers and prices them separately:

- **Hull** pays for damage to the helicopter. Proxy: helicopters *destroyed*. A helicopter
  is destroyed at most once per accident, so the destroyed count is an ordinary Poisson
  count: exact (Garwood) interval, plus the Monte Carlo with FAA survey error used for
  every other rate (rates.mc_rate_interval).
- **Liability** pays for people hurt. Proxy: fatalities onboard, and fatalities + serious
  injuries onboard. People are *not* independent Poisson events: one accident can kill
  five people at once. Treating 222 people as 222 independent events would make the
  interval too narrow. So the people rate is split into two factors,

      people per 100k hours = accidents per 100k hours  x  people per accident
                              (Poisson count, as before)   (severity factor, resampled)

  and each simulation draw multiplies a Gamma draw of the accident count (Garwood pair,
  hours with FAA error) by a bootstrap mean of people per accident (the mission's own
  accidents resampled with replacement). The clustering is then carried by the bootstrap:
  a mission whose total rests on a few multi-fatality accidents gets a wide interval.

A point check: with exactly one person per accident and no survey error, the interval is
the Garwood interval of the accident rate again (tested in tests/test_phase4.py).
"""

from __future__ import annotations

import numpy as np

from heli.rates import PER, draw_hours, garwood_ci, mc_rate_interval


def hull_loss_rate(destroyed: int, hours: float, se_hours: float, n_draws: int, seed: int):
    """Destroyed helicopters per 100k hours: (rate, Garwood lo, hi, MC lo, hi)."""
    lo, hi = garwood_ci(destroyed)
    mc_lo, mc_hi = mc_rate_interval(destroyed, hours, se_hours, n_draws, seed)
    return (
        destroyed / hours * PER,
        float(lo) / hours * PER,
        float(hi) / hours * PER,
        mc_lo,
        mc_hi,
    )


def mc_people_rate_interval(
    people_per_accident: np.ndarray,
    hours: float,
    se_hours: float,
    n_draws: int,
    seed: int,
    alpha: float = 0.05,
) -> tuple[float, float]:
    """95% interval of people per 100k hours, respecting clustering within accidents.

    people_per_accident: one value per accident (zeros included), so its length is the
    accident count n. Each draw: hours ~ truncated Normal(FAA, SE); accidents ~ Gamma(n)
    for the lower bound and Gamma(n + 1) for the upper (the Garwood pair, as everywhere
    in this project); people per accident = mean of a bootstrap resample of the n values.
    """
    x = np.asarray(people_per_accident, dtype=float)
    n = len(x)
    if n == 0:
        # no accidents means no information on people per accident: no interval exists
        raise ValueError("people interval needs at least one accident")
    rng = np.random.default_rng(seed)
    h = draw_hours(hours, se_hours, n_draws, rng)
    # bootstrap means: n_draws resamples of the n accidents
    idx = rng.integers(0, n, size=(n_draws, n))
    boot_mean = x[idx].mean(axis=1)
    g_low = rng.gamma(n, size=n_draws)
    g_high = rng.gamma(n + 1, size=n_draws)
    lower = np.quantile(g_low * boot_mean / h, alpha / 2) * PER
    upper = np.quantile(g_high * boot_mean / h, 1 - alpha / 2) * PER
    return float(lower), float(upper)


def naive_people_interval(people: int, hours: float) -> tuple[float, float]:
    """The *wrong* interval that treats every person as an independent Poisson event.

    Shown only to make the effect of clustering visible next to the correct interval.
    """
    lo, hi = garwood_ci(people)
    return float(lo) / hours * PER, float(hi) / hours * PER
