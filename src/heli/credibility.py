"""Q5: limited-fluctuation credibility and the frequency x severity view.

Limited-fluctuation ("classical") credibility asks: how many events does a segment need
before its own rate can be trusted on its own? A segment with n_full events is given
full credibility (Z = 1). With fewer events,

    Z = min(1, sqrt(n / n_full))
    credibility-weighted rate = Z * segment rate + (1 - Z) * complement rate

The complement here is the portfolio (all-mission) rate over the same years and hours.

n_full comes from the Poisson approximation: the observed count is within +/- k of its
true value with probability P when z_{(1+P)/2} * sqrt(n) <= k * n, i.e.

    n_full = (z_{(1+P)/2} / k)^2        e.g. P = 90%, k = 5%  ->  1,082 events

A known weakness: the method looks only at a segment's own size, not at how different
the segments really are, so a segment that is precisely measured but far from average is
still pulled toward the average. The report shows the effect of this choice.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from heli.rates import PER, draw_hours


def n_full(prob: float = 0.90, k: float = 0.05) -> float:
    """Events needed for full credibility: count within +/- k with probability prob."""
    z = stats.norm.ppf((1 + prob) / 2)
    return float((z / k) ** 2)


def credibility_z(n, n_full_value: float):
    """Z = min(1, sqrt(n / n_full)) for scalar or array n."""
    return np.minimum(1.0, np.sqrt(np.asarray(n, dtype=float) / n_full_value))


def mc_credibility_interval(
    n_seg: float,
    h_seg: float,
    se_seg: float,
    n_rest: float,
    h_rest: float,
    se_rest: float,
    z: float,
    n_draws: int,
    seed: int,
    alpha: float = 0.05,
) -> tuple[float, float]:
    """95% interval of Z * R_segment + (1 - Z) * R_portfolio by simulation.

    The portfolio = this segment + the rest, so the two rates are simulated from the
    segment's and the rest's own counts and hours (the correlation then comes for free).
    Same construction as rates.mc_rate_interval: Gamma(n) draws for the lower bound,
    Gamma(n + 1) for the upper (the Garwood pair), hours ~ truncated Normal(FAA, SE).
    """
    rng = np.random.default_rng(seed)
    hs = draw_hours(h_seg, se_seg, n_draws, rng)
    hr = draw_hours(h_rest, se_rest, n_draws, rng)
    bounds = []
    for extra, q in ((0, alpha / 2), (1, 1 - alpha / 2)):
        gs = rng.gamma(n_seg + extra, size=n_draws) if n_seg + extra > 0 else np.zeros(n_draws)
        gr = rng.gamma(n_rest + extra, size=n_draws) if n_rest + extra > 0 else np.zeros(n_draws)
        r_seg = gs / hs
        r_port = (gs + gr) / (hs + hr)
        bounds.append(float(np.quantile(z * r_seg + (1 - z) * r_port, q) * PER))
    return bounds[0], bounds[1]


def mc_freq_x_severity(
    n_acc: int, n_fatal: int, hours: float, se_hours: float, n_draws: int, seed: int
) -> tuple[float, float, float]:
    """Expected fatal accidents per 100k hours = accident rate x P(fatal | accident).

    Point estimate = n_fatal / hours (the two factors multiply back to the fatal rate).
    Interval: accident rate from Gamma(n + 0.5) / hours and P(fatal) from the Jeffreys
    posterior Beta(f + 0.5, n - f + 0.5), drawn independently. Returns (point, lo, hi).
    """
    rng = np.random.default_rng(seed)
    h = draw_hours(hours, se_hours, n_draws, rng)
    rate = rng.gamma(n_acc + 0.5, size=n_draws) / h
    sev = rng.beta(n_fatal + 0.5, n_acc - n_fatal + 0.5, size=n_draws)
    prod = rate * sev * PER
    return n_fatal / hours * PER, float(np.quantile(prod, 0.025)), float(np.quantile(prod, 0.975))


# --------------------------------------------------------------------------------------
# Buhlmann-Straub credibility (Phase 4b, D-018)
# --------------------------------------------------------------------------------------
# Limited fluctuation asks "is this segment big enough?". Buhlmann-Straub asks a second
# question as well: "how different are the segments really, compared with the noise inside
# each one?". It splits the year-to-year variation of the rates into two parts:
#
#   EPV  (expected process variance)   = how much a segment's yearly rate jumps around its
#                                         own long-run mean (noise; per unit of exposure)
#   VHM  (variance of hypothetical means) = how much the segments' true means differ
#
# and gives each segment the weight Z_i = w_i / (w_i + k), k = EPV / VHM, where w_i is its
# exposure (hours). Segments that differ a lot (large VHM) or are large (big w_i) get Z
# near 1. Unbiased estimators (Klugman, Panjer & Willmot, "Loss Models", Buhlmann-Straub
# nonparametric estimation), with X_ij = rate of segment i in year j and weight w_ij:
#
#   Xbar_i = sum_j w_ij X_ij / w_i                     (= the segment's own pooled rate)
#   Xbar   = sum_i w_i Xbar_i / w                      (hours-weighted collective mean)
#   EPV    = sum_i sum_j w_ij (X_ij - Xbar_i)^2 / sum_i (n_i - 1)
#   VHM    = [sum_i w_i (Xbar_i - Xbar)^2 - EPV (r - 1)] / [w - sum_i w_i^2 / w]
#
# r = number of segments, n_i = years of segment i. VHM can come out negative (the segments
# differ less than the noise suggests); then no segment gets any credibility: Z = 0.


def buhlmann_straub(
    df: pd.DataFrame, group: str, value: str, weight: str
) -> tuple[dict, pd.DataFrame]:
    """Nonparametric Buhlmann-Straub estimates.

    df: one row per segment x period with the observed `value` (a rate) and its `weight`
    (exposure). Returns (summary dict with epv, vhm, k, collective_mean, vhm_negative,
    and a per-segment table: weight, periods, own_mean, z, credibility_estimate).
    """
    d = df[[group, value, weight]].copy()
    d = d[d[weight] > 0]
    w_i = d.groupby(group)[weight].sum()
    n_i = d.groupby(group)[weight].size()
    own = (d[value] * d[weight]).groupby(d[group]).sum() / w_i
    w = w_i.sum()
    collective = float((w_i * own).sum() / w)
    r = len(w_i)
    if r < 2 or (n_i - 1).sum() <= 0:
        raise ValueError("Buhlmann-Straub needs >= 2 segments and >= 2 periods in one")

    dev = d[value] - d[group].map(own)
    epv = float((d[weight] * dev**2).sum() / (n_i - 1).sum())
    vhm = float(((w_i * (own - collective) ** 2).sum() - epv * (r - 1)) / (w - (w_i**2).sum() / w))
    negative = vhm <= 0
    k = np.inf if negative else epv / vhm
    z = pd.Series(0.0, index=w_i.index) if negative else w_i / (w_i + k)
    table = pd.DataFrame(
        {
            "weight": w_i,
            "periods": n_i,
            "own_mean": own,
            "z": z,
            "credibility_estimate": z * own + (1 - z) * collective,
        }
    ).rename_axis(group)
    summary = {
        "epv": epv,
        "vhm": vhm,
        "k": float(k),
        "collective_mean": collective,
        "vhm_negative": bool(negative),
        "segments": r,
        "periods": int(n_i.sum()),
    }
    return summary, table.reset_index()
