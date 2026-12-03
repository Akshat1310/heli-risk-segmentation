"""Q4 trend: has the all-mission accident rate changed over time?

Model (one row per year):
    log(E[accidents_t]) = log(hours_t) + b0 + b1 * (year_t - 2016)
exp(b1) is the rate ratio per year: 0.98 means the rate falls 2% a year.

Interrupted time series (ITS) adds a break after 2016 (USHST's push):
    ... + b2 * post_2016_t + b3 * years_after_2016_t
exp(b2) = immediate level change in 2017; exp(b3) = change in the yearly slope after 2016.

With ~20 annual points and ~20 fatal accidents a year, only fairly large changes can be
detected. `mde_*` computes the minimum detectable effect (80% power, 5% two-sided) from
the model's expected information, and `simulate_power` checks it by simulation, so a
non-significant result is reported together with what it could and could not have found.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats

TREND = "{y} ~ year_centred_2016"
ITS = "{y} ~ year_centred_2016 + post_2016 + years_after_2016"
TERMS = {
    "year_centred_2016": "trend per year",
    "post_2016": "level change in 2017",
    "years_after_2016": "slope change per year after 2016",
}


def _fit(formula: str, df: pd.DataFrame) -> dict:
    """Poisson GLM; standard errors scaled by the dispersion when it is above 1.

    Dispersion = Pearson chi-square / residual df. Above 1 the counts vary more than
    Poisson allows, so the standard errors are multiplied by sqrt(dispersion)
    ("quasi-Poisson"; same rate ratios, wider intervals). Below 1 the plain Poisson
    errors are kept (never narrowed). With ~20 yearly points the negative binomial's
    extra parameter is poorly estimated and often fails to converge (decision D-015).
    """
    off = np.log(df["hours"])
    p = smf.glm(formula, data=df, family=sm.families.Poisson(), offset=off).fit()
    dispersion = float(p.pearson_chi2 / p.df_resid)
    if dispersion > 1:
        res = smf.glm(formula, data=df, family=sm.families.Poisson(), offset=off).fit(scale="X2")
        chosen = "quasi-Poisson"
    else:
        res, chosen = p, "Poisson"
    return {"result": res, "dispersion": dispersion, "chosen": chosen}


def fit_trend(df: pd.DataFrame, outcome: str, its: bool = False) -> dict:
    """Fit the trend (or ITS) model for count column `outcome`; returns fits and a table."""
    formula = (ITS if its else TREND).format(y=outcome)
    fit = _fit(formula, df)
    res = fit["result"]
    ci = res.conf_int()
    rows = []
    for term, label in TERMS.items():
        if term in res.params.index:
            rows.append(
                {
                    "term": label,
                    "rate_ratio": float(np.exp(res.params[term])),
                    "rr_lower": float(np.exp(ci.loc[term].iloc[0])),
                    "rr_upper": float(np.exp(ci.loc[term].iloc[1])),
                    "p_value": float(res.pvalues[term]),
                }
            )
    fit["table"] = pd.DataFrame(rows)
    fit["formula"] = formula
    fit["years"] = f"{int(df['year'].min())}-{int(df['year'].max())}"
    fit["n_years"] = len(df)
    if its:
        # joint Wald test of "no change after 2016" (level and slope together, 2 df),
        # using the (possibly dispersion-scaled) covariance
        w = res.wald_test("post_2016 = 0, years_after_2016 = 0", scalar=True)
        fit["joint_test"] = (float(w.statistic), 2, float(w.pvalue))
    return fit


# --------------------------------------------------------------------------- power

Z_ALPHA = stats.norm.ppf(0.975)
Z_POWER = stats.norm.ppf(0.80)


def _se_under_h0(x: np.ndarray, mu: np.ndarray) -> np.ndarray:
    """Standard errors of the Poisson coefficients from the expected information X' W X,
    W = diag(mu), mu = expected counts if the rate stayed constant (the null hypothesis).
    """
    info = x.T @ (x * mu[:, None])
    return np.sqrt(np.diag(np.linalg.inv(info)))


def mde(df: pd.DataFrame, outcome: str, its: bool = False, dispersion: float = 1.0) -> pd.DataFrame:
    """Minimum detectable effect (80% power, two-sided 5%) for each model term.

    Expressed as the rate ratio that would be detected: e.g. 0.97 per year = a 3%/year fall.
    MDE on the log scale = (z_0.975 + z_0.80) * SE, with SE computed as if the true rate
    were constant at its observed average, then multiplied by sqrt(dispersion) when the
    data are overdispersed (as in the fitted model).
    """
    rate0 = df[outcome].sum() / df["hours"].sum()
    mu = (rate0 * df["hours"]).to_numpy()
    cols = ["year_centred_2016"] + (["post_2016", "years_after_2016"] if its else [])
    x = np.column_stack([np.ones(len(df)), df[cols].to_numpy(dtype=float)])
    se = _se_under_h0(x, mu)[1:] * np.sqrt(max(1.0, dispersion))
    k = Z_ALPHA + Z_POWER
    return pd.DataFrame(
        {
            "term": [TERMS[c] for c in cols],
            "se_log": se,
            "mde_decrease_rr": np.exp(-k * se),
            "mde_increase_rr": np.exp(k * se),
        }
    )


def simulate_power(
    df: pd.DataFrame, outcome: str, rr_per_year: float, n_sims: int, seed: int
) -> float:
    """Share of simulated datasets (Poisson counts, true trend `rr_per_year`) in which the
    trend model finds p < 0.05. Used to check the analytic MDE."""
    rng = np.random.default_rng(seed)
    rate0 = df[outcome].sum() / df["hours"].sum()
    t = df["year_centred_2016"].to_numpy(dtype=float)
    mu = rate0 * df["hours"].to_numpy() * rr_per_year ** (t - t.mean())
    x = sm.add_constant(t)
    off = np.log(df["hours"].to_numpy())
    hits = 0
    for _ in range(n_sims):
        y = rng.poisson(mu)
        res = sm.GLM(y, x, family=sm.families.Poisson(), offset=off).fit()
        hits += res.pvalues[1] < 0.05
    return hits / n_sims


def period_rate(df: pd.DataFrame, n_col: str) -> tuple[float, int, float]:
    """Pooled rate per 100k hours over the rows of df: (rate, events, hours)."""
    n, h = int(df[n_col].sum()), float(df["hours"].sum())
    return 1e5 * n / h, n, h
