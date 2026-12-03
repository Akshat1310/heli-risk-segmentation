"""Phase 3 analysis: frequency by mission, denominator uncertainty and the rate GLM.

`python -m heli analysis` runs `run()`, which
  1. builds the rate table (Garwood exact CI + Monte Carlo CI with survey error) for every
     mission x period, the all-mission total (with the D-001 / D-008 variants) and the
     D-004 air-medical positioning sensitivity;
  2. fits the Poisson and negative-binomial rate models on mart.v_glm_cells;
  3. writes the results to mart.rate_estimates, mart.glm_rate_ratios, mart.glm_fit_stats;
  4. writes docs/frequency_results.md and the charts in docs/img/.
Every number in the report is computed here or in the SQL views it reads.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from sqlalchemy import text

from heli import models, rates
from heli.config import REPO_ROOT, SEED
from heli.db import get_engine
from heli.phase1 import md_table

DOCS = REPO_ROOT / "docs"
FULL_PERIOD = "2008-2024 (excl. 2011)"

# ------------------------------------------------------------------------------ queries

MISSION_WINDOWS_SQL = """
SELECT period, mission_key, accidents, fatal_accidents, hours, se_hours
FROM mart.v_rates_by_mission_window
"""

# All-mission totals over 2008-2024 without 2011 (no FAA survey), three variants.
ALL_MISSION_SQL = """
WITH
yrs AS (
    SELECT r.*, e.rotorcraft_se_hours, e.civil_se_hours
    FROM mart.v_rates_annual AS r
    INNER JOIN mart.fact_exposure_annual AS e ON r.year = e.year
    WHERE e.is_survey_year  -- 2011 (forecast estimate, D-003) is not in this total
)
SELECT
    SUM(accidents) AS accidents,
    SUM(fatal_accidents) AS fatal_accidents,
    SUM(accidents_incl_experimental) AS accidents_incl_exp,
    SUM(fatal_incl_experimental) AS fatal_incl_exp,
    SUM(rotorcraft_hours) AS hours,
    SQRT(SUM(rotorcraft_se_hours ^ 2)) AS se_hours,
    SUM(civil_hours_excl_public_use) AS hours_excl_pu,
    SQRT(SUM(civil_se_hours ^ 2)) AS se_hours_excl_pu
FROM yrs
"""

# D-004: air-ambulance positioning legs (purpose POSI on an air-medical helicopter)
AIR_MED_POSITIONING_SQL = """
SELECT
    COUNT(*) AS accidents,
    COUNT(*) FILTER (WHERE is_fatal) AS fatal_accidents
FROM clean.heli_accident
WHERE in_rate_scope AND mission_segment = 'AIR_MED' AND type_fly = 'POSI' AND ev_year <> 2011
"""

GLM_FUNNEL_SQL = """
SELECT
    (SELECT COUNT(*) FROM mart.fact_accident AS f
     INNER JOIN mart.dim_year AS y ON f.year = y.year
     WHERE f.in_rate_scope AND y.in_mission_rate_years) AS rate_scope_accidents,
    (SELECT COUNT(*) FROM mart.fact_accident AS f
     INNER JOIN mart.dim_year AS y ON f.year = y.year
     WHERE f.in_rate_scope AND y.in_mission_rate_years
       AND f.engine_type_key = 'UNKNOWN') AS unknown_engine,
    (SELECT SUM(accidents) FROM mart.v_glm_cells) AS in_glm_cells,
    (SELECT COUNT(*) FROM mart.v_glm_cells) AS cells,
    (SELECT COUNT(*) FROM mart.v_glm_cells WHERE accidents = 0) AS zero_cells,
    (SELECT STRING_AGG(DISTINCT year || ' ' || mission_key, ', ')
     FROM mart.fact_exposure WHERE engine_type_key = 'UNKNOWN' AND hours > 0)
        AS unsplit_mission_years
"""


# ------------------------------------------------------------------------------ rates


def _rate_rows(
    df: pd.DataFrame, n_col: str, hours_col: str, se_col: str, measure: str
) -> pd.DataFrame:
    """Add rate, Garwood CI and Monte Carlo CI for count column `n_col`."""
    out = df.copy()
    out["measure"] = measure
    out["events"] = out[n_col].astype(int)
    out["hours"] = out[hours_col].astype(float)
    out["se_hours"] = out[se_col].astype(float)
    out["se_pct"] = 100 * out["se_hours"] / out["hours"]
    r, lo, hi = rates.rate_with_ci(out["events"], out["hours"])
    out["rate_per_100k"], out["garwood_lower"], out["garwood_upper"] = r, lo, hi
    mc = [
        rates.mc_rate_interval(n, h, se, seed=SEED)
        for n, h, se in zip(out["events"], out["hours"], out["se_hours"], strict=True)
    ]
    out["mc_lower"] = [m[0] for m in mc]
    out["mc_upper"] = [m[1] for m in mc]
    # how much wider the interval gets once survey error in the hours is added
    out["mc_widening_pct"] = 100 * (
        (out["mc_upper"] - out["mc_lower"]) / (out["garwood_upper"] - out["garwood_lower"]) - 1
    )
    return out


def _both_measures(df, scope, acc="accidents", fat="fatal_accidents", h="hours", se="se_hours"):
    rows = pd.concat(
        [
            _rate_rows(df, acc, h, se, "accidents"),
            _rate_rows(df, fat, h, se, "fatal_accidents"),
        ]
    )
    rows["scope"] = scope
    return rows


RATE_COLS = [
    "scope",
    "variant",
    "period",
    "mission_key",
    "engine_type_key",
    "measure",
    "events",
    "hours",
    "se_hours",
    "se_pct",
    "rate_per_100k",
    "garwood_lower",
    "garwood_upper",
    "mc_lower",
    "mc_upper",
    "mc_widening_pct",
]


def build_rate_table(engine) -> tuple[pd.DataFrame, dict]:
    """Every published rate with both intervals, in one long table."""
    notes: dict = {}

    # 1. mission x period (fixed windows and the full period)
    mw = pd.read_sql(MISSION_WINDOWS_SQL, engine)
    mission = _both_measures(mw, "mission")
    mission["variant"] = "primary"
    mission["engine_type_key"] = "ALL"

    # 2. all missions, full period: primary + D-001 + D-008 variants
    a = pd.read_sql(ALL_MISSION_SQL, engine).iloc[0]
    variants = pd.DataFrame(
        [
            {
                "variant": "primary",
                "accidents": a.accidents,
                "fatal_accidents": a.fatal_accidents,
                "hours": a.hours,
                "se_hours": a.se_hours,
            },
            {
                "variant": "incl. experimental (D-001)",
                "accidents": a.accidents_incl_exp,
                "fatal_accidents": a.fatal_incl_exp,
                "hours": a.hours,
                "se_hours": a.se_hours,
            },
            {
                "variant": "hours excl. public use (D-008)",
                "accidents": a.accidents,
                "fatal_accidents": a.fatal_accidents,
                "hours": a.hours_excl_pu,
                "se_hours": a.se_hours_excl_pu,
            },
        ]
    )
    allm = _both_measures(variants, "all_missions")
    allm["period"], allm["mission_key"], allm["engine_type_key"] = FULL_PERIOD, "ALL", "ALL"

    # 3. D-004: air-medical rate without its positioning legs (moved to OTHER)
    pos = pd.read_sql(AIR_MED_POSITIONING_SQL, engine).iloc[0]
    notes["air_med_positioning"] = pos
    full = mw[mw["period"] == FULL_PERIOD].set_index("mission_key")
    sens = pd.DataFrame(
        [
            {
                "mission_key": "AIR_MED",
                "accidents": full.at["AIR_MED", "accidents"] - pos.accidents,
                "fatal_accidents": full.at["AIR_MED", "fatal_accidents"] - pos.fatal_accidents,
                "hours": full.at["AIR_MED", "hours"],
                "se_hours": full.at["AIR_MED", "se_hours"],
            },
            {
                "mission_key": "OTHER",
                "accidents": full.at["OTHER", "accidents"] + pos.accidents,
                "fatal_accidents": full.at["OTHER", "fatal_accidents"] + pos.fatal_accidents,
                "hours": full.at["OTHER", "hours"],
                "se_hours": full.at["OTHER", "se_hours"],
            },
        ]
    )
    d004 = _both_measures(sens, "sensitivity")
    d004["variant"] = "air-medical positioning moved to OTHER (D-004)"
    d004["period"], d004["engine_type_key"] = FULL_PERIOD, "ALL"

    # 4. mission x engine type, full period, on the GLM cells (same rules as the model)
    cells = pd.read_sql("SELECT * FROM mart.v_glm_cells", engine)
    me = cells.groupby(["mission_key", "engine_type_key"], as_index=False).agg(
        accidents=("accidents", "sum"),
        fatal_accidents=("fatal_accidents", "sum"),
        hours=("hours", "sum"),
        var_hours=("var_hours", "sum"),
    )
    me["se_hours"] = np.sqrt(me["var_hours"])
    mxe = _both_measures(me, "mission_engine")
    mxe["variant"] = "GLM cells (D-009)"
    mxe["period"] = FULL_PERIOD

    table = pd.concat([mission, allm, d004, mxe], ignore_index=True)[RATE_COLS]
    return table, notes


# ------------------------------------------------------------------------------ GLM


def run_glm(engine) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    cells = pd.read_sql("SELECT * FROM mart.v_glm_cells", engine)
    fits = models.fit_rate_models(cells, "accidents")
    p_full, nb_full = fits["poisson_full"], fits["nb_full"]

    lr_p = models.lr_test(p_full, fits["poisson_no_mission"])
    lr_nb = models.lr_test(nb_full, fits["nb_no_mission"])
    od_stat, od_p = models.lr_test_overdispersion(nb_full, p_full)

    # Diagnostic: does the engine effect differ by mission? (main-effects model assumes not)
    inter = smf.glm(
        f"accidents ~ {models.RHS_FULL} + {models.INTERACTION}",
        data=cells,
        family=sm.families.Poisson(),
        offset=np.log(cells["hours"]),
    ).fit()
    inter_stat = 2 * (inter.llf - p_full.llf)
    inter_df = int(inter.df_model - p_full.result.df_model)
    from scipy import stats

    inter_p = float(stats.chi2.sf(inter_stat, inter_df))

    fit_stats = pd.DataFrame(
        [
            {
                "model": f.name,
                "parameters": f.df_model,
                "log_likelihood": f.llf,
                "aic": f.aic,
            }
            for f in fits.values()
        ]
    )
    fit_stats["pearson_dispersion"] = np.nan
    fit_stats.loc[fit_stats["model"] == p_full.name, "pearson_dispersion"] = (
        models.pearson_dispersion(p_full.result)
    )
    fit_stats["nb_alpha"] = np.nan
    fit_stats.loc[fit_stats["model"] == nb_full.name, "nb_alpha"] = float(
        nb_full.result.params["alpha"]
    )

    rr = pd.concat(
        [
            models.rate_ratio_table(nb_full.result, "negative binomial"),
            models.rate_ratio_table(p_full.result, "poisson"),
        ],
        ignore_index=True,
    )
    tests = {
        "cells": cells,
        "lr_mission_poisson": lr_p,
        "lr_mission_nb": lr_nb,
        "overdispersion": (od_stat, od_p),
        "interaction": (float(inter_stat), inter_df, inter_p),
        "interaction_dispersion": float(inter.pearson_chi2 / inter.df_resid),
        "nb_alpha": float(nb_full.result.params["alpha"]),
        "dispersion": models.pearson_dispersion(p_full.result),
        "aic_poisson": p_full.aic,
        "aic_nb": nb_full.aic,
    }
    return rr, fit_stats, tests


# ------------------------------------------------------------------------------ outputs


def write_mart(engine, table: pd.DataFrame, rr: pd.DataFrame, fit_stats: pd.DataFrame) -> None:
    """Results tables for Power BI / Excel. Replaced on every run (idempotent)."""
    comments = {
        "rate_estimates": "Phase 3 rates per 100k hours: Garwood exact CI and Monte Carlo CI "
        "with FAA survey error (10,000 draws, fixed seed). Written by python -m heli analysis.",
        "glm_rate_ratios": "Rate ratios (exp(coef)) with 95% CI from the Poisson and "
        "negative-binomial rate GLMs on mart.v_glm_cells. Written by python -m heli analysis.",
        "glm_fit_stats": "Fit statistics (log-likelihood, AIC, dispersion, NB alpha) of the "
        "rate GLMs. Written by python -m heli analysis.",
    }
    with engine.begin() as conn:
        for name, df in (
            ("rate_estimates", table),
            ("glm_rate_ratios", rr),
            ("glm_fit_stats", fit_stats),
        ):
            df.to_sql(name, conn, schema="mart", if_exists="replace", index=False)
            # COMMENT cannot take a bind parameter; the text is our own constant, quotes doubled
            quoted = comments[name].replace("'", "''")
            conn.execute(text(f"COMMENT ON TABLE mart.{name} IS '{quoted}'"))


def _fmt_ci(r, lo, hi, d=2) -> str:
    return f"{r:.{d}f} ({lo:.{d}f}-{hi:.{d}f})"


def _ci_of(r) -> str:
    return _fmt_ci(r.rate_per_100k, r.garwood_lower, r.garwood_upper)


def _pct_change(new, base) -> float:
    return 100 * (new.rate_per_100k / base.rate_per_100k - 1)


def _mission_table(table: pd.DataFrame, period: str) -> pd.DataFrame:
    t = table[(table["scope"] == "mission") & (table["period"] == period)]
    acc = t[t["measure"] == "accidents"].set_index("mission_key")
    fat = t[t["measure"] == "fatal_accidents"].set_index("mission_key")
    out = pd.DataFrame(
        {
            "mission": acc.index,
            "accidents": acc["events"].to_numpy(),
            "fatal": fat["events"].to_numpy(),
            "flight_hours": acc["hours"].to_numpy(),
            "survey_SE_%": acc["se_pct"].to_numpy(),
            "accident rate (Garwood 95% CI)": [
                _fmt_ci(r.rate_per_100k, r.garwood_lower, r.garwood_upper) for r in acc.itertuples()
            ],
            "with survey error (MC 95% CI)": [
                f"{r.mc_lower:.2f}-{r.mc_upper:.2f}" for r in acc.itertuples()
            ],
            "fatal rate (Garwood 95% CI)": [
                _fmt_ci(r.rate_per_100k, r.garwood_lower, r.garwood_upper) for r in fat.itertuples()
            ],
            "fatal, with survey error": [
                f"{r.mc_lower:.2f}-{r.mc_upper:.2f}" for r in fat.itertuples()
            ],
            "_sort": acc["rate_per_100k"].to_numpy(),
        }
    )
    return out.sort_values("_sort", ascending=False).drop(columns="_sort")


def _window_pivot(table: pd.DataFrame, measure: str) -> pd.DataFrame:
    t = table[(table["scope"] == "mission") & (table["measure"] == measure)].copy()
    t["cell"] = [
        f"{r.rate_per_100k:.2f} ({r.garwood_lower:.2f}-{r.garwood_upper:.2f}) n={r.events}"
        for r in t.itertuples()
    ]
    p = t.pivot_table(index="mission_key", columns="period", values="cell", aggfunc="first")
    order = t[t["period"] == FULL_PERIOD].sort_values("rate_per_100k", ascending=False)[
        "mission_key"
    ]
    p = p.loc[order, sorted(c for c in p.columns if c != FULL_PERIOD) + [FULL_PERIOD]]
    return p.reset_index().rename(columns={"mission_key": "mission"})


def write_report(table, rr, fit_stats, tests, notes, funnel) -> str:
    """docs/frequency_results.md - every number here comes from the objects passed in."""
    full = table[(table["scope"] == "mission") & (table["period"] == FULL_PERIOD)]
    acc_full = full[full["measure"] == "accidents"].sort_values("rate_per_100k", ascending=False)
    fat_full = full[full["measure"] == "fatal_accidents"].sort_values(
        "rate_per_100k", ascending=False
    )
    allm = table[table["scope"] == "all_missions"]
    nb = rr[rr["model"] == "negative binomial"]
    nb_m = nb[nb["factor"] == "mission_key"].sort_values("rate_ratio", ascending=False)
    piston = nb[nb["factor"] == "engine_type_key"].iloc[0]
    trend = nb[nb["factor"] == "year_centred_2016"].iloc[0]
    lr_stat, lr_df, lr_p = tests["lr_mission_nb"]
    i_stat, i_df, i_p = tests["interaction"]
    od_stat, od_p = tests["overdispersion"]
    wid = table[table["scope"] == "mission"]["mc_widening_pct"]
    wid_full = full["mc_widening_pct"]
    se_full = full["se_pct"]
    top, bottom = acc_full.iloc[0], acc_full.iloc[-1]
    pos = notes["air_med_positioning"]
    d004 = table[(table["scope"] == "sensitivity") & (table["measure"] == "accidents")]
    d004 = d004.set_index("mission_key")
    am = acc_full.set_index("mission_key")

    me = table[(table["scope"] == "mission_engine") & (table["measure"] == "accidents")]
    me_hours = me.pivot_table(
        index="mission_key", columns="engine_type_key", values="hours", aggfunc="sum"
    )
    piston_share = 100 * me_hours["PISTON"] / me_hours.sum(axis=1)

    def a(variant, measure):
        r = allm[(allm["variant"] == variant) & (allm["measure"] == measure)].iloc[0]
        return r

    prim_a, prim_f = a("primary", "accidents"), a("primary", "fatal_accidents")
    exp_a = a("incl. experimental (D-001)", "accidents")
    pu_a, pu_f = (
        a("hours excl. public use (D-008)", "accidents"),
        a("hours excl. public use (D-008)", "fatal_accidents"),
    )

    lines = [
        "# Phase 3 results: accident frequency by mission",
        "",
        f"Generated by `python -m heli analysis` on {date.today().isoformat()}. "
        "Do not edit by hand. Rates are per 100,000 flight hours; U.S. civil helicopters "
        f"(experimental excluded, D-001), {FULL_PERIOD}. Exposure = FAA survey hours "
        "including public use (D-008). Intervals are 95%.",
        "",
        "## Headline",
        "",
        f"- **Rates differ strongly by mission.** Highest: {top.mission_key} "
        f"{_fmt_ci(top.rate_per_100k, top.garwood_lower, top.garwood_upper)} accidents per "
        f"100k hours; lowest: {bottom.mission_key} "
        f"{_fmt_ci(bottom.rate_per_100k, bottom.garwood_lower, bottom.garwood_upper)}. "
        f"Likelihood-ratio test for mission in the negative-binomial model: "
        f"chi-square = {lr_stat:.1f} on {lr_df} df, p = {lr_p:.1e}. H0 (equal rates) is rejected.",
        f"- **Adjusted for engine type and year**, the largest rate ratios vs "
        f"{models.MISSION_REF} (the segment with most hours) are "
        + "; ".join(
            f"{r.level} {r.rate_ratio:.1f} ({r.rr_lower:.1f}-{r.rr_upper:.1f})"
            for r in nb_m.head(3).itertuples()
        )
        + f". Unadjusted, {top.mission_key} is "
        f"{top.rate_per_100k / bottom.rate_per_100k:.1f}x {bottom.mission_key}; the gap "
        f"narrows once engine type is held equal because {piston_share[top.mission_key]:.0f}% "
        f"of {top.mission_key} hours are piston vs {piston_share[bottom.mission_key]:.0f}% for "
        f"{bottom.mission_key}. Piston helicopters: {piston.rate_ratio:.2f} "
        f"({piston.rr_lower:.2f}-{piston.rr_upper:.2f}) times the turbine rate within the "
        "same mission.",
        f"- **Survey error in the hours matters little at this level of pooling.** Pooled "
        f"FAA standard errors are {se_full.min():.1f}-{se_full.max():.1f}% of hours over the "
        f"full period, and adding them widens the 95% intervals by {wid_full.min():.1f}-"
        f"{wid_full.max():.1f}% (up to {wid.max():.1f}% in a 5-year window). The count "
        "(Poisson) uncertainty dominates.",
        f"- **All-mission rate:** {_ci_of(prim_a)} accidents and {_ci_of(prim_f)} "
        "fatal accidents per 100k hours.",
        "",
        "## 1. Rates by mission, full period",
        "",
        "Garwood = exact Poisson interval with hours treated as known. MC = 10,000 Monte "
        "Carlo draws with hours ~ Normal(FAA estimate, FAA SE) truncated at 0 and counts "
        "from the Gamma pair behind the Garwood interval, so the only difference between "
        "the two intervals is the survey error (method in `src/heli/rates.py`).",
        "",
        md_table(_mission_table(table, FULL_PERIOD), floatfmt="{:,.1f}"),
        "",
        "Ranking by **fatal** rate: "
        + ", ".join(f"{r.mission_key} {r.rate_per_100k:.2f}" for r in fat_full.itertuples())
        + ".",
        "",
        "![Accident and fatal-accident rates by mission](img/p3_rates_by_mission.png)",
        "",
        "## 2. Rates by mission and fixed window",
        "",
        "Pooled windows only (no single-year mission rates, sample-size rule). 2008-2012 "
        "has 4 surveyed years (no 2011); 2023-2024 has 2. Cell = rate (Garwood 95% CI) n = "
        "accidents. Differences between windows are descriptive here: change over time is "
        "tested in Phase 4 (Q4), not in this table.",
        "",
        "### Accident rate",
        "",
        md_table(_window_pivot(table, "accidents")),
        "",
        "### Fatal-accident rate",
        "",
        md_table(_window_pivot(table, "fatal_accidents")),
        "",
        "## 3. All-mission rate and the denominator variants (D-001, D-008)",
        "",
        md_table(
            allm.assign(
                rate=[
                    _fmt_ci(r.rate_per_100k, r.garwood_lower, r.garwood_upper)
                    for r in allm.itertuples()
                ],
                mc=[f"{r.mc_lower:.2f}-{r.mc_upper:.2f}" for r in allm.itertuples()],
            )[["variant", "measure", "events", "hours", "rate", "mc"]].rename(
                columns={"rate": "rate (Garwood 95% CI)", "mc": "with survey error (MC)"}
            )
        ),
        "",
        f"- D-001: including experimental helicopters adds {exp_a.events - prim_a.events} "
        f"accidents and moves the accident rate from {prim_a.rate_per_100k:.2f} to "
        f"{exp_a.rate_per_100k:.2f} (+{_pct_change(exp_a, prim_a):.1f}%). "
        "Their hours are not in the FAA rotorcraft total, so the primary rate excludes them.",
        f"- D-008: removing public-use hours from the denominator raises the accident rate "
        f"to {pu_a.rate_per_100k:.2f} (+{_pct_change(pu_a, prim_a):.0f}%) "
        f"and the fatal rate to {pu_f.rate_per_100k:.2f}. The primary figure keeps them, as "
        "USHST and Saleh et al. do.",
        "",
        "## 4. Sensitivity: air-medical positioning legs (D-004)",
        "",
        f"{pos.accidents} air-medical accidents ({pos.fatal_accidents} fatal) were positioning "
        "flights of an air-ambulance helicopter and are counted as AIR_MED. Moving them to "
        f"OTHER changes AIR_MED from {am.at['AIR_MED', 'rate_per_100k']:.2f} to "
        f"{d004.at['AIR_MED', 'rate_per_100k']:.2f} "
        f"({d004.at['AIR_MED', 'garwood_lower']:.2f}-{d004.at['AIR_MED', 'garwood_upper']:.2f}) "
        f"and OTHER from {am.at['OTHER', 'rate_per_100k']:.2f} to "
        f"{d004.at['OTHER', 'rate_per_100k']:.2f}. "
        + (
            "AIR_MED stays among the lowest-rate segments either way."
            if d004.at["AIR_MED", "rate_per_100k"] < acc_full["rate_per_100k"].median()
            else "This changes AIR_MED's position relative to the median segment."
        ),
        "",
        "## 5. Rate model (Poisson vs negative binomial)",
        "",
        "Model: `accidents ~ mission + engine_type + (year - 2016)`, offset `log(hours)`. "
        "Unit = one year x mission x engine cell (`mart.v_glm_cells`, rules in D-009). "
        "FAA publishes hours for every mission x engine combination, so the two are crossed "
        "in one model.",
        "",
        "**Which accidents are in the model:**",
        "",
        f"- rate-scope accidents in years with the FAA use split: {funnel.rate_scope_accidents:,}",
        f"- minus engine type unknown (no hours cell to match): {funnel.unknown_engine}",
        f"- minus mission-years whose FAA hours are not split by engine "
        f"({funnel.unsplit_mission_years}): "
        f"{int(funnel.rate_scope_accidents - funnel.unknown_engine - funnel.in_glm_cells)}",
        f"- = **{int(funnel.in_glm_cells):,} accidents in {funnel.cells} cells** "
        f"({funnel.zero_cells} cells with zero accidents)",
        "",
        "**Fit statistics:**",
        "",
        md_table(fit_stats.sort_values("model"), floatfmt="{:,.3f}"),
        "",
        f"- Poisson Pearson dispersion = {tests['dispersion']:.2f}: the counts vary about "
        f"{tests['dispersion']:.0f} times more than a Poisson model allows (overdispersion), so "
        "Poisson standard errors are too small.",
        f"- Negative binomial: alpha = {tests['nb_alpha']:.3f}; LR test of alpha = 0: "
        f"chi-square = {od_stat:.1f}, p = {od_p:.1e} (boundary-corrected). AIC "
        f"{tests['aic_nb']:.1f} vs {tests['aic_poisson']:.1f} for Poisson. **The negative "
        "binomial is the reported model.**",
        f"- LR test for mission: NB chi-square = {lr_stat:.1f} on {lr_df} df (p = {lr_p:.1e}); "
        f"Poisson {tests['lr_mission_poisson'][0]:.1f} (overstated by the overdispersion).",
        f"- Diagnostic: adding a mission x engine interaction to the Poisson model improves "
        f"the fit (LR chi-square = {i_stat:.1f} on {i_df} df, p = {i_p:.1e}) and lowers the "
        f"dispersion to {tests['interaction_dispersion']:.2f}. So the piston/turbine gap is "
        "not the same in every mission; the main-effects rate ratios below are averages "
        "over missions. The mission x engine rates in section 6 show where the gap differs.",
        "",
        "**Rate ratios, negative binomial** (reference: mission "
        f"{models.MISSION_REF}, engine {models.ENGINE_REF}):",
        "",
        md_table(
            nb[["factor", "level", "rate_ratio", "rr_lower", "rr_upper", "p_value"]].assign(
                p_value=nb["p_value"].map(lambda p: f"{p:.1e}" if p < 0.001 else f"{p:.3f}")
            ),
            floatfmt="{:,.3f}",
        ),
        "",
        f"The year term ({trend.rate_ratio:.3f} per year, 95% CI {trend.rr_lower:.3f}-"
        f"{trend.rr_upper:.3f}) only adjusts for drift here; the trend question (Q4) is "
        "tested properly in Phase 4.",
        "",
        "![Rate ratios by mission, negative-binomial GLM](img/p3_rate_ratios.png)",
        "",
        "## 6. Mission x engine type, full period (GLM cells)",
        "",
        md_table(_mission_engine_table(table), floatfmt="{:,.1f}"),
        "",
        "## Notes and limits",
        "",
        "- Mission hours include public-use flying, which FAA does not split by mission "
        "(D-008). Segments where government flying is common (aerial observation, air "
        "medical, aerial application) are likely biased low.",
        "- FAA standard errors are combined assuming independent survey errors across use "
        "categories, engine types and years (variances added).",
        "- The mission crosswalk is a documented judgement call "
        "(`reference/mission_crosswalk.csv`).",
        "",
    ]
    md = "\n".join(lines)
    (DOCS / "frequency_results.md").write_bytes(md.encode("utf-8"))
    return md


def _mission_engine_table(table: pd.DataFrame) -> pd.DataFrame:
    t = table[(table["scope"] == "mission_engine") & (table["measure"] == "accidents")]
    out = t.assign(
        rate=[_fmt_ci(r.rate_per_100k, r.garwood_lower, r.garwood_upper) for r in t.itertuples()]
    )[["mission_key", "engine_type_key", "events", "hours", "rate"]]
    return out.rename(
        columns={
            "mission_key": "mission",
            "engine_type_key": "engine",
            "events": "accidents",
            "rate": "accident rate (Garwood 95% CI)",
        }
    ).sort_values(["mission", "engine"])


def run() -> int:
    from heli import charts, sqlrun

    engine = get_engine()
    # Phase 5 views read the tables written below; drop them first (rebuilt at the end)
    with engine.begin() as conn:
        sqlrun.drop_output_views(conn)
    table, notes = build_rate_table(engine)
    rr, fit_stats, tests = run_glm(engine)
    funnel = pd.read_sql(GLM_FUNNEL_SQL, engine).iloc[0]
    write_mart(engine, table, rr, fit_stats)
    charts.phase3(table, rr, FULL_PERIOD)
    write_report(table, rr, fit_stats, tests, notes, funnel)
    print(
        f"analysis: {len(table)} rate rows, {len(rr)} rate ratios -> mart; "
        "docs/frequency_results.md and docs/img/p3_*.png written"
    )
    # Phase 4: severity, cause mix, trend, credibility (reads the same mart)
    from heli import phase4

    code = phase4.run()
    if code != 0:
        return code
    # Phase 5: rate card + Power BI views over the tables just written, and their checks
    print("analysis: building output views (sql/06_outputs) and their checks")
    return sqlrun.build_outputs()
