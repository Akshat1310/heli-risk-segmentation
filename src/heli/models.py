"""Rate model (Q1): Poisson and negative-binomial GLMs with a log(hours) offset.

Model:  log(E[accidents]) = log(hours) + b0 + b_mission + b_engine + b_year * (year - 2016)

The offset log(hours) has its coefficient fixed at 1, so the model describes the *rate*
accidents / hours, and exp(b) is a **rate ratio**: e.g. exp(b_PERSONAL) = 5 means personal
flying has 5 times the accident rate of the reference mission, at the same engine type
and year.

Poisson assumes variance = mean. If the counts vary more than that (overdispersion), the
Poisson standard errors are too small and its p-values too optimistic. The negative
binomial (NB2) adds one parameter, alpha: variance = mean + alpha * mean^2. We fit both,
report the dispersion statistic and AIC, and test alpha = 0 with a likelihood-ratio test.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats

# Reference levels: the categories every rate ratio is compared with. Rule: the level
# with the most flight hours, so the baseline itself is estimated as precisely as possible.
MISSION_REF = "AERIAL_OBS"
ENGINE_REF = "TURBINE"

RHS_FULL = (
    f"C(mission_key, Treatment('{MISSION_REF}'))"
    f" + C(engine_type_key, Treatment('{ENGINE_REF}'))"
    " + year_centred_2016"
)
# same factor spellings as RHS_FULL, so patsy codes only the extra interaction columns
INTERACTION = (
    f"C(mission_key, Treatment('{MISSION_REF}')):C(engine_type_key, Treatment('{ENGINE_REF}'))"
)
RHS_NO_MISSION = f"C(engine_type_key, Treatment('{ENGINE_REF}')) + year_centred_2016"


@dataclass
class Fit:
    name: str
    result: object  # statsmodels results object
    llf: float
    aic: float
    df_model: int  # number of estimated parameters (incl. intercept and NB alpha)


def _poisson(formula: str, cells: pd.DataFrame) -> object:
    return smf.glm(
        formula,
        data=cells,
        family=sm.families.Poisson(),
        offset=np.log(cells["hours"]),
    ).fit()


def _negbin(formula: str, cells: pd.DataFrame) -> object:
    # Discrete NB2 model: estimates alpha by maximum likelihood together with the betas.
    return smf.negativebinomial(
        formula, data=cells, offset=np.log(cells["hours"]), loglike_method="nb2"
    ).fit(disp=0, maxiter=500, method="bfgs")


def fit_rate_models(cells: pd.DataFrame, outcome: str = "accidents") -> dict[str, Fit]:
    """Fit Poisson and NB, each with and without mission (for the LR test of mission)."""
    fits = {}
    for name, rhs in (("full", RHS_FULL), ("no_mission", RHS_NO_MISSION)):
        p = _poisson(f"{outcome} ~ {rhs}", cells)
        fits[f"poisson_{name}"] = Fit(f"Poisson ({name})", p, p.llf, p.aic, int(p.df_model) + 1)
        nb = _negbin(f"{outcome} ~ {rhs}", cells)
        if not nb.mle_retvals.get("converged", True):
            raise RuntimeError(f"Negative-binomial model ({name}) did not converge.")
        fits[f"nb_{name}"] = Fit(f"Negative binomial ({name})", nb, nb.llf, nb.aic, len(nb.params))
    return fits


def pearson_dispersion(poisson_result) -> float:
    """Pearson chi-square / residual df. About 1 = Poisson fits; well above 1 = overdispersed."""
    return float(poisson_result.pearson_chi2 / poisson_result.df_resid)


def lr_test(full: Fit, reduced: Fit) -> tuple[float, int, float]:
    """Likelihood-ratio test of nested models: (statistic, df, p-value)."""
    stat = 2 * (full.llf - reduced.llf)
    df = full.df_model - reduced.df_model
    return float(stat), int(df), float(stats.chi2.sf(stat, df))


def lr_test_overdispersion(nb: Fit, poisson: Fit) -> tuple[float, float]:
    """LR test of alpha = 0 (Poisson) vs alpha > 0 (NB).

    alpha = 0 sits on the edge of the allowed values, so the usual chi-square(1) p-value is
    halved (the statistic follows a 50:50 mixture of 0 and chi-square(1) under H0).
    """
    stat = max(0.0, 2 * (nb.llf - poisson.llf))
    return float(stat), float(0.5 * stats.chi2.sf(stat, 1))


def rate_ratio_table(result, model: str) -> pd.DataFrame:
    """exp(coef) with 95% CIs and p-values, one row per term (intercept and alpha dropped)."""
    ci = result.conf_int()
    out = pd.DataFrame(
        {
            "model": model,
            "term_raw": result.params.index,
            "coef": result.params.to_numpy(),
            "se": result.bse.to_numpy(),
            "rate_ratio": np.exp(result.params.to_numpy()),
            "rr_lower": np.exp(ci.iloc[:, 0].to_numpy()),
            "rr_upper": np.exp(ci.iloc[:, 1].to_numpy()),
            "p_value": result.pvalues.to_numpy(),
        }
    )
    out = out[~out["term_raw"].isin(["Intercept", "alpha"])].copy()
    # "C(mission_key, Treatment('AERIAL_OBS'))[T.PERSONAL]" -> factor mission_key, level PERSONAL
    parsed = out["term_raw"].str.extract(r"C\((\w+),.*\)\[T\.(\w+)\]")
    out["factor"] = parsed[0].fillna(out["term_raw"])
    out["level"] = parsed[1].fillna("per year (trend)")
    out["reference"] = (
        out["factor"].map({"mission_key": MISSION_REF, "engine_type_key": ENGINE_REF}).fillna("")
    )
    cols = ["model", "factor", "level", "reference", "rate_ratio", "rr_lower", "rr_upper"]
    return out[[*cols, "p_value", "coef", "se"]].reset_index(drop=True)
