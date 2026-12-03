"""Phase 4 analysis: severity (Q2, Q3), cause mix (6.7), trend (Q4), credibility (Q5) and
frequency x severity (6.10).

`python -m heli analysis` runs Phase 3 and then `run()` here, which
  1. computes every result table from the mart views (nothing is typed in by hand),
  2. writes them to mart.* for Power BI and the Excel calculator,
  3. draws docs/img/p4_*.png and writes the reports (heli.phase4_report).
Fixed seed everywhere (config.SEED), so reruns give identical numbers.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import stats
from sqlalchemy import text

from heli import credibility as cred
from heli import hull_liability as hl
from heli import rates
from heli import severity as sv
from heli import trend as tr
from heli.config import SEED
from heli.db import get_engine

FULL_PERIOD = "2008-2024 (excl. 2011)"
# The air-medical replication excludes nothing else; Baker et al. report these 3 ORs
# (abstract of Ann Emerg Med 2006;47:351-356, https://stacks.cdc.gov/view/cdc/191782)
BAKER_2006 = pd.DataFrame(
    [
        ("post_crash_fire_i", "Post-crash fire", 16.1, 5.0, 51.5),
        ("imc", "Bad weather (ours: IMC)", 8.0, 2.4, 26.0),
        ("night", "Darkness (ours: night)", 3.2, 1.3, 7.9),
    ],
    columns=["factor", "label", "published_or", "published_lo", "published_hi"],
)
# Saleh et al. 2019 (PLOS One), quoting their companion study, 2005-2015
SALEH = {"total": 4.8, "fatal": 0.7, "accidents": 1628}
# Credibility standards: (name, probability, tolerance). The first is the primary one.
STANDARDS = [("classical 90% / +-5%", 0.90, 0.05), ("looser 90% / +-10%", 0.90, 0.10)]


@dataclass
class Results:
    """Everything the report and charts need, computed once."""

    sev_mission: pd.DataFrame = None
    chi2_mission: dict = None
    fits: dict = field(default_factory=dict)
    odds_ratios: pd.DataFrame = None
    model_fit: pd.DataFrame = None
    lr_mission: dict = field(default_factory=dict)
    vif: pd.DataFrame = None
    calibration: pd.DataFrame = None
    missingness: pd.DataFrame = None
    air_med: pd.DataFrame = None
    cause_table: pd.DataFrame = None
    cause_test: dict = None
    cause_severity: pd.DataFrame = None
    trend_annual: pd.DataFrame = None
    trend: pd.DataFrame = None
    replication: pd.DataFrame = None
    power_check: dict = None
    credibility: pd.DataFrame = None
    freq_sev: pd.DataFrame = None
    hull_liability: pd.DataFrame = None
    buhlmann: pd.DataFrame = None
    buhlmann_summary: dict = field(default_factory=dict)
    notes: dict = field(default_factory=dict)


# =============================================================================== severity


def severity_by_mission(sev: pd.DataFrame, freq: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Q2: P(fatal | accident) by mission with exact CIs, vs the frequency ranking."""
    g = sev.groupby("mission_key").agg(accidents=("fatal", "size"), fatal=("fatal", "sum"))
    lo, hi = sv.exact_prop_ci(g["fatal"], g["accidents"])
    g["pct_fatal"] = 100 * g["fatal"] / g["accidents"]
    g["pct_lower"], g["pct_upper"] = 100 * lo, 100 * hi
    g = g.join(freq.set_index("mission_key")[["accident_rate_per_100k"]])
    g["severity_rank"] = g["pct_fatal"].rank(ascending=False, method="min").astype(int)
    g["frequency_rank"] = g["accident_rate_per_100k"].rank(ascending=False).astype(int)
    tab = pd.crosstab(sev["mission_key"], sev["fatal"])
    chi = sv.chi_square_with_residuals(tab)
    tau = stats.kendalltau(g["severity_rank"], g["frequency_rank"])
    chi["kendall_tau"], chi["kendall_p"] = float(tau.statistic), float(tau.pvalue)
    return g.reset_index().sort_values("pct_fatal", ascending=False), chi


def severity_models(sev: pd.DataFrame, res: Results) -> None:
    """Q3 logistic models: complete case vs explicit unknown, + fire, + air-medical."""
    rows = sev[~sev["has_unknown_condition"]]
    res.notes["severity_rows_dropped"] = int(sev["has_unknown_condition"].sum())
    res.notes["severity_rows_dropped_fatal"] = int(
        sev.loc[sev["has_unknown_condition"], "fatal"].sum()
    )
    am = rows[rows["mission_key"] == "AIR_MED"]
    specs = [
        ("Mission only (all accidents)", sv.MISSION_ONLY, sev),
        ("Mission only (model rows)", sv.MISSION_ONLY, rows),
        ("Main, complete case", sv.MAIN_CC, rows),
        ("Main, explicit unknown", sv.MAIN_UNKNOWN, rows),
        ("Main + post-crash fire", sv.WITH_FIRE, rows),
        ("Air medical (Baker replication)", sv.AIR_MED_REPLICATION, am),
    ]
    for name, formula, data in specs:
        res.fits[name] = sv.fit_logit(name, formula, data)
    res.odds_ratios = pd.concat(
        [sv.odds_ratio_table(f) for f in res.fits.values()], ignore_index=True
    )

    # LR test for mission inside each main model (same rows, mission removed)
    mission_term = sv._c("mission_key") + " + "
    for name in ("Main, complete case", "Main, explicit unknown"):
        full = res.fits[name]
        reduced = sv.fit_logit(
            name + " w/o mission",
            full.formula.replace(mission_term, ""),
            full.result.model.data.frame,
        )
        res.lr_mission[name] = sv.lr_test(full, reduced)

    fit_rows = []
    for f in res.fits.values():
        cal = sv.calibration_table(f) if f.n >= 200 else None
        hl = sv.hosmer_lemeshow(cal) if cal is not None else (np.nan, 0, np.nan)
        fit_rows.append(
            {
                "model": f.name,
                "rows": f.n,
                "fatal": f.events,
                "parameters": f.parameters,
                "events_per_parameter": f.epv,
                "aic": f.result.aic,
                "hosmer_lemeshow_p": hl[2],
                "max_vif": sv.vif_table(f)["vif"].max() if f.parameters > 1 else np.nan,
            }
        )
    res.model_fit = pd.DataFrame(fit_rows)
    primary = res.fits["Main, explicit unknown"]
    res.vif = sv.vif_table(primary)
    res.calibration = sv.calibration_table(primary)

    # how missing pilot hours relate to the outcome (why the two versions differ)
    miss = rows.assign(
        total_hours_missing=rows["log_pic_total"].isna(),
        time_in_type_missing=rows["log_pic_in_type"].isna(),
    )
    res.missingness = (
        miss.groupby("fatal")[["total_hours_missing", "time_in_type_missing"]]
        .mean()
        .mul(100)
        .rename(index={0: "non-fatal", 1: "fatal"})
        .reset_index()
        .rename(columns={"fatal": "outcome"})
    )

    # air-medical replication next to Baker et al.
    ours = res.odds_ratios[res.odds_ratios["model"] == "Air medical (Baker replication)"]
    res.air_med = BAKER_2006.merge(
        ours[["factor", "odds_ratio", "or_lower", "or_upper", "p_value"]], on="factor"
    )
    res.notes["air_med_rows"] = res.fits["Air medical (Baker replication)"].n
    res.notes["air_med_fatal"] = res.fits["Air medical (Baker replication)"].events
    res.notes["air_med_unknown_weather"] = int(
        sev[(sev["mission_key"] == "AIR_MED") & sev["has_unknown_condition"]].shape[0]
    )
    # FAA AM-21/19 compared fatal shares of EMS vs non-EMS accidents 2008-2018 with
    # homebuilt helicopters removed; same cut of our data (all AIR_MED rows have the NTSB
    # air_medical flag, crosswalk rule 10)
    win = sev[sev["year"].between(2008, 2018) & (sev["experimental"] == 0)]
    is_ems = win["mission_key"] == "AIR_MED"
    res.notes["ems_fatal_pct"] = (
        100 * win.loc[is_ems, "fatal"].mean(),
        int(is_ems.sum()),
        100 * win.loc[~is_ems, "fatal"].mean(),
        int((~is_ems).sum()),
    )
    fire_am = am[am["post_crash_fire"].fillna(False)]
    res.notes["air_med_fire"] = (len(fire_am), int(fire_am["fatal"].sum()))


def cause_mix(engine, res: Results) -> None:
    """6.7: defining event x mission, chi-square with Holm-corrected adjusted residuals."""
    cm = pd.read_sql("SELECT * FROM mart.v_cause_mix", engine)
    tab = cm.pivot_table(
        index="mission_key", columns="cause_group", values="accidents", aggfunc="sum", fill_value=0
    )
    test = sv.chi_square_with_residuals(tab)
    if test["min_expected"] < 5:
        raise RuntimeError(
            f"Cause-mix table has an expected count of {test['min_expected']:.2f} < 5; "
            "collapse more groups in sql/05_views/04_severity_causes.sql"
        )
    res.cause_table, res.cause_test = tab, test
    by_cause = cm.groupby("cause_group")[["accidents", "fatal_accidents"]].sum()
    lo, hi = sv.exact_prop_ci(by_cause["fatal_accidents"], by_cause["accidents"])
    by_cause["pct_fatal"] = 100 * by_cause["fatal_accidents"] / by_cause["accidents"]
    by_cause["pct_lower"], by_cause["pct_upper"] = 100 * lo, 100 * hi
    res.cause_severity = by_cause.reset_index().sort_values("pct_fatal", ascending=False)


def cause_cells_long(res: Results) -> pd.DataFrame:
    """The 4 mission x cause matrices as one long table (one row per cell)."""
    t = res.cause_test

    def long(df: pd.DataFrame, name: str) -> pd.DataFrame:
        return (
            df.rename_axis(index="mission_key", columns="cause_group")
            .reset_index()
            .melt(id_vars="mission_key", var_name="cause_group", value_name=name)
        )

    out = long(res.cause_table, "observed")
    for df, name in (
        (t["expected"], "expected"),
        (t["adj_resid"], "adjusted_residual"),
        (t["p_holm"], "p_holm"),
    ):
        out = out.merge(long(df, name), on=["mission_key", "cause_group"])
    return out


# =============================================================================== trend


def trend_analysis(engine, res: Results) -> None:
    """Q4: replicate Saleh et al. (2005-2015), then extend to 2005-2024 with an ITS."""
    d = pd.read_sql("SELECT * FROM mart.v_trend_annual ORDER BY year", engine)
    res.trend_annual = d
    rep = d[d["year"] <= 2015]

    # --- replication: pooled rates under two accident definitions, +- 2011
    rows = []
    for label, sub in (("2005-2015", rep), ("2005-2015 excl. 2011", rep[rep["year"] != 2011])):
        for definition, acc, fat in (
            ("ours (no public use, no experimental)", "accidents", "fatal_accidents"),
            (
                "incl. public-use accidents (D-014)",
                "accidents_incl_public_use",
                "fatal_incl_public_use",
            ),
        ):
            for measure, col in (("accidents", acc), ("fatal_accidents", fat)):
                rate, n, h = tr.period_rate(sub, col)
                _, lo, hi = rates.rate_with_ci(n, h)
                rows.append(
                    {
                        "years": label,
                        "definition": definition,
                        "measure": measure,
                        "events": n,
                        "hours": h,
                        "rate_per_100k": rate,
                        "garwood_lower": float(lo),
                        "garwood_upper": float(hi),
                        "published": SALEH["total" if measure == "accidents" else "fatal"],
                    }
                )
    res.replication = pd.DataFrame(rows)
    res.replication["diff_pct"] = 100 * (
        res.replication["rate_per_100k"] / res.replication["published"] - 1
    )

    # --- trend models
    out = []
    analyses = [
        ("replicate", "2005-2015", rep, False, "accidents"),
        ("replicate", "2005-2015", rep, False, "fatal_accidents"),
        ("replicate (incl. public use)", "2005-2015", rep, False, "accidents_incl_public_use"),
        ("replicate (incl. public use)", "2005-2015", rep, False, "fatal_incl_public_use"),
        ("extend", "2005-2024", d, False, "accidents"),
        ("extend", "2005-2024", d, False, "fatal_accidents"),
        ("extend (2008-2024 only)", "2008-2024", d[d["year"] >= 2008], False, "accidents"),
        ("extend (2008-2024 only)", "2008-2024", d[d["year"] >= 2008], False, "fatal_accidents"),
        ("ITS", "2005-2024", d, True, "accidents"),
        ("ITS", "2005-2024", d, True, "fatal_accidents"),
        ("ITS excl. 2011 (D-003)", "2005-2024 excl. 2011", d[d["year"] != 2011], True, "accidents"),
        (
            "ITS excl. 2011 (D-003)",
            "2005-2024 excl. 2011",
            d[d["year"] != 2011],
            True,
            "fatal_accidents",
        ),
        ("ITS (2008-2024 only)", "2008-2024", d[d["year"] >= 2008], True, "accidents"),
        ("ITS (2008-2024 only)", "2008-2024", d[d["year"] >= 2008], True, "fatal_accidents"),
    ]
    for analysis, years, sub, its, outcome in analyses:
        fit = tr.fit_trend(sub, outcome, its)
        m = tr.mde(sub, outcome, its, fit["dispersion"]).set_index("term")
        t = fit["table"].copy()
        t["mde_decrease_rr"] = t["term"].map(m["mde_decrease_rr"])
        t["mde_increase_rr"] = t["term"].map(m["mde_increase_rr"])
        t.insert(0, "analysis", analysis)
        t.insert(1, "years", years)
        t.insert(2, "outcome", outcome)
        t["model"] = fit["chosen"]
        t["dispersion"] = fit["dispersion"]
        t["joint_test_p"] = fit.get("joint_test", (np.nan, 0, np.nan))[2]
        out.append(t)
    res.trend = pd.concat(out, ignore_index=True)

    # simulation check of the analytic MDE: power at the MDE should be close to 80%
    row = res.trend[
        (res.trend["analysis"] == "extend") & (res.trend["outcome"] == "fatal_accidents")
    ].iloc[0]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        power = tr.simulate_power(d, "fatal_accidents", row["mde_decrease_rr"], 2000, SEED)
    res.power_check = {"rr_per_year": float(row["mde_decrease_rr"]), "power": power, "sims": 2000}


# =============================================================================== Q5


def credibility_table(engine, res: Results) -> None:
    """mart.credibility_rates: raw rate, Z, credibility-weighted rate and its interval."""
    mw = pd.read_sql(
        "SELECT mission_key, accidents, fatal_accidents, hours, se_hours "
        "FROM mart.v_rates_by_mission_window WHERE period = %(p)s",
        engine,
        params={"p": FULL_PERIOD},
    )
    tot_h, tot_var = mw["hours"].sum(), (mw["se_hours"] ** 2).sum()
    rows = []
    for measure in ("accidents", "fatal_accidents"):
        tot_n = mw[measure].sum()
        port = tot_n / tot_h * rates.PER
        for std_name, prob, k in STANDARDS:
            nf = cred.n_full(prob, k)
            for r in mw.itertuples():
                n = int(getattr(r, measure))
                z = float(cred.credibility_z(n, nf))
                raw = n / r.hours * rates.PER
                g_lo, g_hi = rates.garwood_ci(n)
                lo, hi = cred.mc_credibility_interval(
                    n,
                    r.hours,
                    r.se_hours,
                    tot_n - n,
                    tot_h - r.hours,
                    float(np.sqrt(tot_var - r.se_hours**2)),
                    z,
                    rates.N_DRAWS,
                    SEED,
                )
                rows.append(
                    {
                        "mission_key": r.mission_key,
                        "measure": measure,
                        "standard": std_name,
                        "is_primary_standard": std_name == STANDARDS[0][0],
                        "n_full": nf,
                        "events": n,
                        "hours": r.hours,
                        "raw_rate_per_100k": raw,
                        "raw_lower": float(g_lo) / r.hours * rates.PER,
                        "raw_upper": float(g_hi) / r.hours * rates.PER,
                        "z": z,
                        "portfolio_rate_per_100k": port,
                        "credibility_rate_per_100k": z * raw + (1 - z) * port,
                        "credibility_lower": lo,
                        "credibility_upper": hi,
                        "period": FULL_PERIOD,
                    }
                )
    res.credibility = pd.DataFrame(rows)


def frequency_x_severity(engine, res: Results) -> None:
    """6.10: expected fatal accidents per 100k hours = accident rate x P(fatal | accident)."""
    mw = pd.read_sql(
        "SELECT mission_key, accidents, fatal_accidents, hours, se_hours "
        "FROM mart.v_rates_by_mission_window WHERE period = %(p)s",
        engine,
        params={"p": FULL_PERIOD},
    )
    allm = pd.DataFrame(
        [
            {
                "mission_key": "ALL",
                "accidents": mw["accidents"].sum(),
                "fatal_accidents": mw["fatal_accidents"].sum(),
                "hours": mw["hours"].sum(),
                "se_hours": float(np.sqrt((mw["se_hours"] ** 2).sum())),
            }
        ]
    )
    rows = []
    for r in pd.concat([mw, allm], ignore_index=True).itertuples():
        n, f = int(r.accidents), int(r.fatal_accidents)
        rate, a_lo, a_hi = rates.rate_with_ci(n, r.hours)
        p_lo, p_hi = sv.exact_prop_ci(f, n)
        point, lo, hi = cred.mc_freq_x_severity(n, f, r.hours, r.se_hours, rates.N_DRAWS, SEED)
        rows.append(
            {
                "mission_key": r.mission_key,
                "accidents": n,
                "fatal_accidents": f,
                "hours": r.hours,
                "accident_rate_per_100k": float(rate),
                "accident_rate_lower": float(a_lo),
                "accident_rate_upper": float(a_hi),
                "pct_fatal": 100 * f / n,
                "pct_fatal_lower": 100 * float(p_lo),
                "pct_fatal_upper": 100 * float(p_hi),
                "expected_fatal_per_100k": point,
                "expected_fatal_lower": lo,
                "expected_fatal_upper": hi,
                "period": FULL_PERIOD,
            }
        )
    res.freq_sev = pd.DataFrame(rows)


# =============================================================================== Phase 4b

# measure name -> (column with the per-accident value, label)
HULL_LIABILITY_MEASURES = {
    "hull_loss": ("is_destroyed", "Helicopters destroyed"),
    "fatalities": ("fatalities_onboard", "Fatalities onboard"),
    "fatal_or_serious": ("fatal_or_serious_onboard", "Fatalities + serious injuries onboard"),
}


def hull_liability_table(engine, res: Results) -> None:
    """D-017: hull-loss rate (Poisson) and people rates (accidents x people per accident)."""
    acc = pd.read_sql(
        "SELECT * FROM mart.v_hull_liability_accidents ORDER BY ev_id, aircraft_key", engine
    )
    mw = pd.read_sql("SELECT * FROM mart.v_hull_liability_by_mission", engine)
    if (mw["accidents"] != mw["rate_view_accidents"]).any():
        raise RuntimeError("v_hull_liability_by_mission accidents differ from the Phase 3 rates")
    allm = {
        "mission_key": "ALL",
        "hours": mw["hours"].sum(),
        "se_hours": float(np.sqrt((mw["se_hours"] ** 2).sum())),
        "damage_unknown": mw["damage_unknown"].sum(),
    }
    segments = [(r.mission_key, r.hours, r.se_hours, r.damage_unknown) for r in mw.itertuples()]
    segments.append(tuple(allm.values()))
    rows = []
    for mission, hours, se, unknown in segments:
        sub = acc if mission == "ALL" else acc[acc["mission_key"] == mission]
        n_acc = len(sub)
        for measure, (col, label) in HULL_LIABILITY_MEASURES.items():
            x = sub[col].astype(int).to_numpy()
            events = int(x.sum())
            if measure == "hull_loss":
                rate, p_lo, p_hi, mc_lo, mc_hi = hl.hull_loss_rate(
                    events, hours, se, rates.N_DRAWS, SEED
                )
                method = "Garwood (exact Poisson) | MC: Garwood Gamma pair + FAA hours error"
            else:
                rate = events / hours * rates.PER
                p_lo, p_hi = hl.naive_people_interval(events, hours)
                mc_lo, mc_hi = hl.mc_people_rate_interval(x, hours, se, rates.N_DRAWS, SEED)
                method = (
                    "naive Poisson on people (too narrow, shown for contrast) | MC: accident "
                    "Gamma pair x bootstrap people per accident + FAA hours error"
                )
            rows.append(
                {
                    "mission_key": mission,
                    "measure": measure,
                    "measure_label": label,
                    "accidents": n_acc,
                    "events": events,
                    "per_accident": events / n_acc,
                    "max_per_accident": int(x.max()),
                    "accidents_with_event": int((x > 0).sum()),
                    "hours": hours,
                    "se_hours": se,
                    "rate_per_100k": rate,
                    "poisson_lower": p_lo,
                    "poisson_upper": p_hi,
                    "mc_lower": mc_lo,
                    "mc_upper": mc_hi,
                    "damage_unknown": int(unknown) if measure == "hull_loss" else 0,
                    "interval_method": method,
                    "period": FULL_PERIOD,
                }
            )
    out = pd.DataFrame(rows)
    # rank among missions (1 = highest rate) for each measure, next to the accident rate rank
    m = out["mission_key"] != "ALL"
    out["rank"] = (
        out[m].groupby("measure")["rate_per_100k"].rank(ascending=False, method="min")
    ).astype("Int64")
    res.hull_liability = out


def buhlmann_table(engine, res: Results) -> None:
    """D-018: Buhlmann-Straub credibility next to own rates and limited fluctuation."""
    yr = pd.read_sql(
        "SELECT r.year, r.mission_key, r.accidents, r.fatal_accidents, r.hours "
        "FROM mart.v_rates_by_mission_year AS r "
        "INNER JOIN mart.dim_year AS y ON r.year = y.year "
        "WHERE y.in_mission_rate_years AND r.hours > 0 ORDER BY r.mission_key, r.year",
        engine,
    )
    # survey SE of each mission's full-period hours (for the interval of the weighted rate)
    se = pd.read_sql(
        "SELECT mission_key, se_hours FROM mart.v_rates_by_mission_window WHERE period = %(p)s",
        engine,
        params={"p": FULL_PERIOD},
    ).set_index("mission_key")["se_hours"]
    tot_var = float((se**2).sum())
    c = res.credibility
    rows, summary = [], {}
    for measure in ("accidents", "fatal_accidents"):
        d = yr.assign(rate=yr[measure] / yr["hours"] * rates.PER)
        s, t = cred.buhlmann_straub(d, "mission_key", "rate", "hours")
        summary[measure] = s
        lf = c[c["measure"] == measure]
        prim = lf[lf["is_primary_standard"]].set_index("mission_key")
        loose = lf[~lf["is_primary_standard"]].set_index("mission_key")
        tot_n, tot_h = prim["events"].sum(), prim["hours"].sum()
        for r in t.itertuples():
            p = prim.loc[r.mission_key]
            if abs(r.own_mean - p.raw_rate_per_100k) > 1e-9 * max(1.0, p.raw_rate_per_100k):
                raise RuntimeError(f"Buhlmann own mean differs from the pooled rate: {r}")
            lo, hi = cred.mc_credibility_interval(
                int(p.events),
                p.hours,
                se[r.mission_key],
                tot_n - int(p.events),
                tot_h - p.hours,
                float(np.sqrt(tot_var - se[r.mission_key] ** 2)),
                float(r.z),
                rates.N_DRAWS,
                SEED,
            )
            # robustness: Z if the true spread of segment means (VHM) were 10x smaller
            z10 = 0.0 if s["vhm_negative"] else float(r.weight / (r.weight + 10 * s["k"]))
            rows.append(
                {
                    "mission_key": r.mission_key,
                    "measure": measure,
                    "events": int(p.events),
                    "hours": p.hours,
                    "years": int(r.periods),
                    "own_rate_per_100k": p.raw_rate_per_100k,
                    "own_lower": p.raw_lower,
                    "own_upper": p.raw_upper,
                    "lf_classical_z": p.z,
                    "lf_classical_rate": p.credibility_rate_per_100k,
                    "lf_looser_z": loose.loc[r.mission_key, "z"],
                    "lf_looser_rate": loose.loc[r.mission_key, "credibility_rate_per_100k"],
                    "buhlmann_z": float(r.z),
                    "buhlmann_rate_per_100k": float(r.credibility_estimate),
                    "buhlmann_lower": lo,
                    "buhlmann_upper": hi,
                    "buhlmann_z_if_vhm_tenth": z10,
                    "collective_mean_per_100k": s["collective_mean"],
                    "epv": s["epv"],
                    "vhm": s["vhm"],
                    "k_hours": s["k"],
                    "vhm_negative": s["vhm_negative"],
                    "period": FULL_PERIOD,
                }
            )
    res.buhlmann = pd.DataFrame(rows)
    res.buhlmann_summary = summary


# =============================================================================== output

MART_TABLES = {
    "severity_by_mission": (
        "sev_mission",
        "P(fatal | accident) by mission 2008-2024 (incl. experimental), exact CI, ranks.",
    ),
    "severity_odds_ratios": (
        "odds_ratios",
        "Odds ratios (95% Wald CI) of every Phase 4 logistic model; hours per doubling.",
    ),
    "severity_model_fit": ("model_fit", "Fit statistics of the Phase 4 logistic models."),
    "cause_mix_cells": (
        "cause_cells",
        "Mission x defining-event group: observed, expected, adjusted residual, Holm p.",
    ),
    "trend_results": (
        "trend",
        "Q4 trend and ITS rate ratios with 95% CI and minimum detectable effects.",
    ),
    "credibility_rates": (
        "credibility",
        "Q5 limited-fluctuation credibility: raw rate, Z, credibility-weighted rate, CI.",
    ),
    "frequency_severity": (
        "freq_sev",
        "Expected fatal accidents per 100k hours = accident rate x P(fatal | accident).",
    ),
    "hull_liability_rates": (
        "hull_liability",
        "Phase 4b (D-017) hull-loss rate (helicopters destroyed) and liability proxies "
        "(fatalities, fatalities + serious injuries onboard) per 100k hours by mission, "
        "2008-2024 excl. 2011, rate scope. poisson_* = Garwood (naive for people); mc_* = "
        "Monte Carlo with FAA hours error (people: accident count x bootstrap people per "
        "accident).",
    ),
    "buhlmann_credibility": (
        "buhlmann",
        "Phase 4b (D-018) Buhlmann-Straub credibility by mission (annual mission rates "
        "weighted by hours, 2011 excluded) next to own rates and limited-fluctuation Z/rates.",
    ),
}


def write_mart(engine, res: Results) -> None:
    res.cause_cells = cause_cells_long(res)  # type: ignore[attr-defined]
    with engine.begin() as conn:
        for table, (attr, comment) in MART_TABLES.items():
            df = getattr(res, attr)
            df.to_sql(table, conn, schema="mart", if_exists="replace", index=False)
            quoted = (comment + " Written by python -m heli analysis.").replace("'", "''")
            conn.execute(text(f"COMMENT ON TABLE mart.{table} IS '{quoted}'"))


def compute(engine) -> Results:
    res = Results()
    sev = sv.prepare(pd.read_sql("SELECT * FROM mart.v_severity_model", engine))
    freq = pd.read_sql(
        "SELECT mission_key, accident_rate_per_100k FROM mart.v_rates_by_mission_window "
        "WHERE period = %(p)s",
        engine,
        params={"p": FULL_PERIOD},
    )
    res.sev_mission, res.chi2_mission = severity_by_mission(sev, freq)
    severity_models(sev, res)
    cause_mix(engine, res)
    trend_analysis(engine, res)
    credibility_table(engine, res)
    frequency_x_severity(engine, res)
    hull_liability_table(engine, res)
    buhlmann_table(engine, res)
    return res


def run() -> int:
    from heli import charts, phase4_report

    engine = get_engine()
    res = compute(engine)
    write_mart(engine, res)
    charts.phase4(res)
    phase4_report.write_all(res)
    print(
        f"analysis (phase 4): {len(MART_TABLES)} result tables -> mart; "
        "docs/severity_results.md, trend_results.md, replication.md, "
        "credibility_results.md and docs/img/p4_*.png written"
    )
    return 0
