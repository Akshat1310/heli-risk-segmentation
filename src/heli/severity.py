"""Severity (Q2, Q3) and cause-mix (6.7) statistics. No flight hours are needed here.

Severity = P(fatal | accident): of the helicopters that had an accident, what share had
at least one death. It is modelled with **logistic regression**:

    log( p / (1 - p) ) = b0 + b1*x1 + ...      p = P(fatal)

exp(b) is an **odds ratio** (OR): how many times the odds of a fatal outcome are
multiplied when x goes from the reference level to this level, other variables held
equal. OR = 1 means no association. Odds are not probabilities: when p is large (night
IMC accidents are often fatal) an OR overstates the change in probability, so the
reports also show raw percentages.

This module holds pure functions (data in, numbers out) so they can be unit-tested; the
orchestration and report live in `heli.phase4`.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.outliers_influence import variance_inflation_factor

# Reference levels: the level with the most accidents (same rule as D-010: the baseline
# with the most data is estimated most precisely, so every comparison is as tight as possible).
REFS = {
    "mission_key": "PERSONAL",
    "light_group": "DAY",
    "phase_model": "MANEUVERING",
    "engine_type_key": "PISTON",
}


def _c(col: str) -> str:
    return f"C({col}, Treatment('{REFS[col]}'))"


MISSION_ONLY = f"fatal ~ {_c('mission_key')}"
# Q3 main model, as in the brief (section 6.6), plus the experimental flag (D-001)
CONDITIONS = (
    f"{_c('mission_key')} + {_c('light_group')} + imc + {_c('phase_model')}"
    f" + {_c('engine_type_key')} + experimental"
)
MAIN_CC = f"fatal ~ {CONDITIONS} + log_pic_total + log_pic_in_type"
MAIN_UNKNOWN = (
    f"fatal ~ {CONDITIONS} + log_pic_total_f + log_pic_in_type_f"
    " + pic_total_missing + pic_in_type_missing"
)
WITH_FIRE = MAIN_UNKNOWN + " + post_crash_fire_i"
# Air-medical replication of Baker et al. (2006): their three adjusted factors only,
# because the subgroup is small (about 40 fatal accidents -> about 3 parameters at 10 EPV)
AIR_MED_REPLICATION = "fatal ~ night + imc + post_crash_fire_i"


# ------------------------------------------------------------------------- proportions


def exact_prop_ci(k, n, alpha: float = 0.05) -> tuple[np.ndarray, np.ndarray]:
    """Clopper-Pearson (exact binomial) CI for k successes out of n.

    Built from Beta quantiles, the binomial counterpart of the Garwood Poisson interval
    used for rates: valid for small n, never outside [0, 1].
    """
    k = np.asarray(k, dtype=float)
    n = np.asarray(n, dtype=float)
    lo = np.where(k > 0, stats.beta.ppf(alpha / 2, k, n - k + 1), 0.0)
    hi = np.where(k < n, stats.beta.ppf(1 - alpha / 2, k + 1, n - k), 1.0)
    return lo, hi


# ------------------------------------------------------------------------- data prep


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Add the 'explicit unknown' versions of the pilot-hours terms.

    Missing log hours are set to the mean of the known values and a 0/1 flag marks them
    (the missing-indicator method). The flag's OR then says how the outcome differs when
    the hours are unknown - which here is itself informative: hours are missing more
    often when the pilot died and could not be interviewed.
    """
    out = df.copy()
    for col, flag in (
        ("log_pic_total", "pic_total_missing"),
        ("log_pic_in_type", "pic_in_type_missing"),
    ):
        out[flag] = out[col].isna().astype(int)
        out[f"{col}_f"] = out[col].fillna(out[col].mean())
    out["post_crash_fire_i"] = out["post_crash_fire"].map({True: 1, False: 0})
    return out


# ------------------------------------------------------------------------- models


@dataclass
class LogitFit:
    name: str
    formula: str
    result: object
    n: int
    events: int
    parameters: int  # excluding the intercept

    @property
    def epv(self) -> float:
        """Events per variable: fatal accidents per estimated slope (rule of thumb >= 10)."""
        return self.events / self.parameters


def fit_logit(name: str, formula: str, data: pd.DataFrame) -> LogitFit:
    """Binomial GLM (logit link). Rows with a missing model variable are dropped by patsy."""
    res = smf.glm(formula, data=data, family=sm.families.Binomial()).fit()
    y = res.model.endog
    return LogitFit(name, formula, res, int(res.nobs), int(y.sum()), int(res.df_model))


# term label "C(phase_model, Treatment('MANEUVERING'))[T.ENROUTE]" -> ("phase_model", "ENROUTE")
_TERM = r"C\((\w+),.*\)\[T\.(\w+)\]"

# hours terms are reported per doubling of hours, which is easier to read than per log unit
HOURS_TERMS = {"log_pic_total", "log_pic_in_type", "log_pic_total_f", "log_pic_in_type_f"}


def odds_ratio_table(fit: LogitFit) -> pd.DataFrame:
    """exp(coef) with 95% Wald CIs. Log-hours terms are converted to 'per doubling'."""
    res = fit.result
    ci = res.conf_int()
    out = pd.DataFrame(
        {
            "model": fit.name,
            "term_raw": res.params.index,
            "coef": res.params.to_numpy(),
            "se": res.bse.to_numpy(),
            "ci_lo": ci.iloc[:, 0].to_numpy(),
            "ci_hi": ci.iloc[:, 1].to_numpy(),
            "p_value": res.pvalues.to_numpy(),
        }
    )
    out = out[out["term_raw"] != "Intercept"].copy()
    # log(1+h) rises by ~ln 2 when hours double, so OR per doubling = exp(ln2 * coef)
    scale = np.where(out["term_raw"].isin(HOURS_TERMS), np.log(2), 1.0)
    out["odds_ratio"] = np.exp(scale * out["coef"])
    out["or_lower"] = np.exp(scale * out["ci_lo"])
    out["or_upper"] = np.exp(scale * out["ci_hi"])
    parsed = out["term_raw"].str.extract(_TERM)
    out["factor"] = parsed[0].fillna(out["term_raw"])
    out["level"] = parsed[1].fillna(
        out["term_raw"].map(lambda t: "per doubling of hours" if t in HOURS_TERMS else "yes vs no")
    )
    out["reference"] = out["factor"].map(REFS).fillna("")
    cols = ["model", "factor", "level", "reference", "odds_ratio", "or_lower", "or_upper"]
    return out[[*cols, "p_value", "coef", "se"]].reset_index(drop=True)


def lr_test(full: LogitFit, reduced: LogitFit) -> tuple[float, int, float]:
    """Likelihood-ratio test of nested logistic models fitted on the same rows."""
    if full.n != reduced.n:
        raise ValueError("LR test needs both models on the same rows")
    stat = 2 * (full.result.llf - reduced.result.llf)
    df = full.parameters - reduced.parameters
    return float(stat), int(df), float(stats.chi2.sf(stat, df))


def vif_table(fit: LogitFit) -> pd.DataFrame:
    """Variance inflation factor of every column of the design matrix.

    VIF = 1 / (1 - R^2) of one predictor regressed on all others: how much its variance is
    inflated by correlation with the others. Rule of thumb: > 5 worth a look, > 10 a problem.
    """
    x = pd.DataFrame(fit.result.model.exog, columns=fit.result.model.exog_names)
    rows = [
        {"term": c, "vif": float(variance_inflation_factor(x.to_numpy(), i))}
        for i, c in enumerate(x.columns)
        if c != "Intercept"
    ]
    return pd.DataFrame(rows).sort_values("vif", ascending=False).reset_index(drop=True)


def calibration_table(fit: LogitFit, groups: int = 10) -> pd.DataFrame:
    """Predicted vs observed fatal share in deciles of predicted risk."""
    p = np.asarray(fit.result.fittedvalues)
    y = np.asarray(fit.result.model.endog)
    d = pd.DataFrame({"p": p, "y": y})
    # rank first so ties do not produce unequal or duplicate bins
    d["decile"] = pd.qcut(d["p"].rank(method="first"), groups, labels=False) + 1
    t = d.groupby("decile").agg(n=("y", "size"), observed=("y", "sum"), expected=("p", "sum"))
    t["observed_pct"] = 100 * t["observed"] / t["n"]
    t["predicted_pct"] = 100 * t["expected"] / t["n"]
    return t.reset_index()


def hosmer_lemeshow(cal: pd.DataFrame) -> tuple[float, int, float]:
    """Hosmer-Lemeshow goodness-of-fit on the decile table: (chi2, df, p). Large p = no
    evidence of miscalibration."""
    o, e, n = cal["observed"], cal["expected"], cal["n"]
    stat = float((((o - e) ** 2) / (e * (1 - e / n))).sum())
    df = len(cal) - 2
    return stat, df, float(stats.chi2.sf(stat, df))


# ------------------------------------------------------------------------- tables


def chi_square_with_residuals(table: pd.DataFrame) -> dict:
    """Chi-square test of independence plus adjusted standardised residuals.

    Adjusted residual = (O - E) / sqrt(E (1 - row share)(1 - column share)); under H0 it is
    ~ N(0, 1), so |r| > 1.96 flags a cell. Many cells are tested at once, so each cell's
    p-value is Holm-corrected (controls the chance of any false flag at 5%).
    """
    obs = table.to_numpy(dtype=float)
    chi2, p, dof, expected = stats.chi2_contingency(obs, correction=False)
    n = obs.sum()
    row = obs.sum(axis=1, keepdims=True) / n
    col = obs.sum(axis=0, keepdims=True) / n
    adj = (obs - expected) / np.sqrt(expected * (1 - row) * (1 - col))
    p_cell = 2 * stats.norm.sf(np.abs(adj))
    holm = multipletests(p_cell.ravel(), method="holm")[1].reshape(p_cell.shape)
    as_df = lambda a: pd.DataFrame(a, index=table.index, columns=table.columns)  # noqa: E731
    # Cramer's V: effect size from 0 (independent) to 1, comparable across table sizes
    v = float(np.sqrt(chi2 / (n * (min(obs.shape) - 1))))
    return {
        "chi2": float(chi2),
        "dof": int(dof),
        "p": float(p),
        "cramers_v": v,
        "expected": as_df(expected),
        "min_expected": float(expected.min()),
        "adj_resid": as_df(adj),
        "p_holm": as_df(holm),
    }
