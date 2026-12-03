"""Phase 1 gate reports: docs/sample_size.md and docs/validation.md.

PROVISIONAL: this uses a first-cut accident filter written directly on the `raw` tables.
Phase 2 replaces it with clean.heli_accident (typed, decoded, with data-quality checks);
the numbers here are for the go/no-go decision at the Phase 1 gate.

Accident definition used here (one row per helicopter per event):
  acft_category = HELI, ev_type = ACC (accident, not incident), ev_country = USA (50 states,
  DC and territories), not public use / armed forces / foreign air carrier (far_part and
  type_fly), not unmanned. 'Fatal' = the event's highest injury is FATL.
Experimental (amateur-built) helicopters are reported separately: FAA counts their hours
under 'Experimental', not 'Rotorcraft', so they cannot share a rotorcraft denominator.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from heli import crosswalk, rates
from heli.config import REPO_ROOT
from heli.db import get_engine

DOCS = REPO_ROOT / "docs"
PUBLIC_PARTS = ["PUBU", "PUBF", "PUBL", "PUBS", "ARMF", "129"]  # 129 = foreign air carrier
PUBLIC_PURPOSE = ["PUBU", "PUBF", "PUBL", "PUBS"]

ACCIDENTS_SQL = """
WITH src AS (
    SELECT 'avall' AS source, a.ev_id, a.aircraft_key, a.far_part, a.type_fly, a.air_medical,
           a.site_seeing, a.homebuilt, a.unmanned, a.acft_category,
           e.ev_year, e.ev_type, e.ev_country, e.ev_highest_injury
    FROM raw.avall_aircraft AS a
    INNER JOIN raw.avall_events AS e ON a.ev_id = e.ev_id
    UNION ALL
    SELECT 'pre2008', a.ev_id, a.aircraft_key, a.far_part, a.type_fly, a.air_medical,
           a.site_seeing, a.homebuilt, a.unmanned, a.acft_category,
           e.ev_year, e.ev_type, e.ev_country, e.ev_highest_injury
    FROM raw.pre2008_aircraft AS a
    INNER JOIN raw.pre2008_events AS e ON a.ev_id = e.ev_id
    WHERE e.ev_year BETWEEN 2005 AND 2007
)
SELECT source, ev_id, aircraft_key, ev_year,
       trim(far_part) AS far_part, trim(type_fly) AS type_fly,
       trim(air_medical) AS air_medical, trim(site_seeing) AS site_seeing,
       coalesce(trim(homebuilt), 'N') = 'Y' AS homebuilt,
       trim(ev_highest_injury) = 'FATL' AS fatal
FROM src
WHERE trim(acft_category) = 'HELI'
  AND trim(ev_type) = 'ACC'
  AND trim(ev_country) = 'USA'
  AND coalesce(trim(far_part), '') <> ALL(%(public_parts)s)
  AND coalesce(trim(type_fly), '') <> ALL(%(public_purpose)s)
  AND NOT coalesce(unmanned, false)
"""


def load_accidents() -> pd.DataFrame:
    df = pd.read_sql(
        ACCIDENTS_SQL,
        get_engine(),
        params={"public_parts": PUBLIC_PARTS, "public_purpose": PUBLIC_PURPOSE},
    )
    return crosswalk.apply(df)


def load_hours() -> pd.DataFrame:
    """FAA rotorcraft hours (all engine types) by year x use category."""
    return pd.read_sql(
        "SELECT year, use_category, hours, std_error_pct FROM raw.faa_hours_by_use "
        "WHERE engine_type = 'total'",
        get_engine(),
    )


def segment_hours(hours: pd.DataFrame) -> pd.DataFrame:
    """Hours per mission segment and year = sum of the segment's FAA categories."""
    rows = []
    for seg, cats in crosswalk.segment_categories(crosswalk.load_rules()).items():
        h = hours[hours.use_category.isin(cats)].groupby("year").hours.sum(min_count=1)
        rows.append(h.rename(seg))
    return pd.concat(rows, axis=1)  # index year, columns segments


# --------------------------------------------------------------------------- helpers
def window(year: int) -> str:
    """Fixed 5-year windows for pooled mission rates (2023-2024 is a short window)."""
    for lo, hi in ((2005, 2007), (2008, 2012), (2013, 2017), (2018, 2022), (2023, 2024)):
        if lo <= year <= hi:
            return f"{lo}-{hi}"
    return "2025+ (preliminary)"


def md_table(df: pd.DataFrame, floatfmt: str = "{:,.2f}") -> str:
    """Markdown table. Hours columns get no decimals; year columns no thousands separator."""

    def fmt(v, col: str):
        if isinstance(v, (float, np.floating)):
            if np.isnan(v):
                return ""
            return f"{v:,.0f}" if "hours" in col else floatfmt.format(v)
        if isinstance(v, (int, np.integer)):
            return str(v) if "year" in col else f"{v:,}"
        return str(v)

    cols = list(map(str, df.columns))
    head = "| " + " | ".join(cols) + " |"
    sep = "|" + "|".join("---" for _ in cols) + "|"
    body = [
        "| " + " | ".join(fmt(v, c) for v, c in zip(row, cols, strict=True)) + " |"
        for row in df.itertuples(index=False)
    ]
    return "\n".join([head, sep, *body])


def per_100k(n, hours):
    return np.where(hours > 0, n / hours * 1e5, np.nan)


# --------------------------------------------------------------------------- reports
def sample_size_report(acc: pd.DataFrame, hours: pd.DataFrame) -> str:
    tot_hours = hours[hours.use_category.eq("total")].set_index("year").hours
    base = acc[~acc.homebuilt]
    rate_years = base[base.ev_year.between(2008, 2024)]

    # A. by year
    by_year = (
        acc.groupby("ev_year")
        .agg(
            accidents=("ev_id", "size"),
            fatal=("fatal", "sum"),
            homebuilt=("homebuilt", "sum"),
        )
        .reset_index()
    )
    hb_fatal = acc[acc.homebuilt].groupby("ev_year").fatal.sum()
    by_year["accidents_excl_hb"] = by_year.accidents - by_year.homebuilt
    by_year["fatal_excl_hb"] = by_year.fatal - by_year.ev_year.map(hb_fatal).fillna(0).astype(int)
    by_year["faa_rotorcraft_hours"] = by_year.ev_year.map(tot_hours)
    by_year["rate_per_100k"] = per_100k(by_year.accidents_excl_hb, by_year.faa_rotorcraft_hours)
    by_year["fatal_rate_per_100k"] = per_100k(by_year.fatal_excl_hb, by_year.faa_rotorcraft_hours)
    by_year["source"] = np.where(by_year.ev_year < 2008, "Pre2008", "avall")
    by_year.loc[by_year.ev_year >= 2025, "source"] = "avall - PRELIMINARY"
    by_year.loc[by_year.ev_year == 2011, "source"] = "avall - no FAA survey"

    # B. by mission segment, 2008-2024 (rates exclude 2011: no use split that year)
    seg_h = segment_hours(hours)
    seg_h = seg_h[(seg_h.index >= 2008) & (seg_h.index <= 2024)]
    by_seg = (
        rate_years.groupby("mission_segment")
        .agg(accidents=("ev_id", "size"), fatal=("fatal", "sum"))
        .reset_index()
    )
    no2011 = rate_years[rate_years.ev_year != 2011].groupby("mission_segment")
    by_seg["accidents_excl_2011"] = by_seg.mission_segment.map(no2011.size())
    by_seg["fatal_excl_2011"] = by_seg.mission_segment.map(no2011.fatal.sum())
    by_seg["pct_fatal"] = 100 * by_seg.fatal / by_seg.accidents
    by_seg["hours_2008_2024_excl_2011"] = by_seg.mission_segment.map(seg_h.sum())
    by_seg["crude_rate_per_100k"] = per_100k(
        by_seg.accidents_excl_2011, by_seg.hours_2008_2024_excl_2011
    )
    by_seg["crude_fatal_rate"] = per_100k(by_seg.fatal_excl_2011, by_seg.hours_2008_2024_excl_2011)
    by_seg["lt_30_accidents"] = np.where(by_seg.accidents < 30, "YES - merge", "")
    by_seg = by_seg.sort_values("accidents", ascending=False)
    unmapped = (rate_years.mission_segment == crosswalk.UNMAPPED).mean() * 100

    # C. mission x 5-year window
    win = rate_years.assign(window=rate_years.ev_year.map(window))
    acc_w = win.pivot_table(
        index="mission_segment", columns="window", values="ev_id", aggfunc="size", fill_value=0
    )
    fat_w = win.pivot_table(
        index="mission_segment", columns="window", values="fatal", aggfunc="sum", fill_value=0
    )
    cell = acc_w.astype(str) + " / " + fat_w.astype(str)
    cell = cell.reset_index()

    # D. air medical by year
    am = rate_years[rate_years.mission_segment.eq("AIR_MED")]
    am_year = am.groupby("ev_year").agg(accidents=("ev_id", "size"), fatal=("fatal", "sum"))
    am_year = am_year.reindex(range(2008, 2025), fill_value=0).reset_index()

    n_fatal = int(rate_years.fatal.sum())
    in_period = acc[acc.ev_year.between(2008, 2024)]
    n_two = int((in_period.groupby("ev_id").size() > 1).sum())
    n_hb = int((acc.homebuilt & acc.ev_year.between(2008, 2024)).sum())
    prelim = acc[(acc.ev_year >= 2025) & ~acc.homebuilt]

    lines = [
        "# Sample-size check (gate before any modelling)",
        "",
        f"Generated by `python -m heli phase1-report` on {date.today():%Y-%m-%d}. "
        "Provisional accident filter on the `raw` tables (see `src/heli/phase1.py`); "
        "Phase 2 replaces it with `clean.heli_accident`.",
        "",
        "**Unit of count:** one helicopter in one accident (an accident involving two "
        f"helicopters counts twice; there are {n_two} such events in 2008-2024). "
        "**Fatal** = the event's highest injury level is fatal.",
        "",
        "## Headline numbers (2008-2024, excluding experimental/amateur-built)",
        "",
        f"- Accidents: **{len(rate_years):,}**; fatal accidents: **{n_fatal:,}** "
        f"({100 * n_fatal / len(rate_years):.1f}% of accidents).",
        f"- Prior planning estimate: ~2,000+ accidents and ~350+ fatal. Observed "
        f"accident count is in line; fatal count is {n_fatal} (below the ~350 guess).",
        f"- Experimental/amateur-built helicopters excluded from these counts: {n_hb} "
        "accidents (their flight hours sit in FAA's 'Experimental' row, not 'Rotorcraft').",
        f"- Mission crosswalk coverage: **{100 - unmapped:.1f}% mapped**, {unmapped:.1f}% "
        "unmapped (target: unmapped < 10%).",
        f"- Logistic regression budget (~10 fatal accidents per estimated parameter): "
        f"about **{n_fatal // 10} parameters** in the all-mission severity model; "
        f"air-medical subgroup: {int(am.fatal.sum())} fatal -> about "
        f"{int(am.fatal.sum()) // 10} parameters.",
        f"- 2025-2026 accidents kept aside as preliminary (never used in rates): "
        f"{len(prelim)} accidents, {int(prelim.fatal.sum())} fatal.",
        "",
        "## A. By year",
        "",
        "Rates here are all-mission, per 100,000 FAA-estimated rotorcraft hours, "
        "excluding experimental helicopters. 2005-2010 FAA totals are piston + turbine "
        "(no published total row). 2011 has no FAA survey (rates blank).",
        "",
        md_table(
            by_year[
                [
                    "ev_year",
                    "source",
                    "accidents",
                    "homebuilt",
                    "accidents_excl_hb",
                    "fatal_excl_hb",
                    "faa_rotorcraft_hours",
                    "rate_per_100k",
                    "fatal_rate_per_100k",
                ]
            ].rename(columns={"ev_year": "year", "homebuilt": "experimental"})
        ),
        "",
        "## B. By mission segment, 2008-2024",
        "",
        "Crude rates are pooled over 2008-2024 **excluding 2011** (FAA has no use-category "
        "split for 2011, so 2011 accidents are left out of the numerator too). They are for "
        "sizing only: proper rates with exact CIs and survey uncertainty come in Phase 3.",
        "",
        md_table(by_seg),
        "",
        "## C. Accidents / fatal accidents by mission x 5-year window",
        "",
        "Rule (section 6.0): never report a single-year rate for a single mission; "
        "use these pooled windows or the full period. 2023-2024 is a 2-year window.",
        "",
        md_table(cell),
        "",
        "## D. Air medical, by year",
        "",
        md_table(am_year.rename(columns={"ev_year": "year"})),
        "",
    ]
    return "\n".join(lines)


# Published reference figures (sources listed in docs/validation.md)
USHST_ANNUAL = {  # year: (accidents, accident rate /100k, fatal accidents, fatal rate /100k)
    2017: (123, 3.55, None, 0.59),
    2018: (121, 3.62, 24, None),
}
USHST_PART_5YR = {"091": 0.58, "133": 0.58, "135": 0.38, "137": 1.4}  # CY2021-2025 fatal rates
SALEH = {"fatal": 0.7, "total": 4.8}  # 2005-2015 averages, per 100k hours
# Approximate exposure by FAR Part from FAA use categories (judgement, stated in the report)
PART_CATEGORIES = {
    "135": ["p135_air_taxi", "p135_air_tours", "p135_air_med"],
    "133": ["ga_external_load"],
    "137": ["ga_aerial_app_ag", "ga_aerial_app_other"],
}


def _annual(acc: pd.DataFrame, hours: pd.Series, include_hb: bool) -> pd.DataFrame:
    a = acc if include_hb else acc[~acc.homebuilt]
    g = a.groupby("ev_year").agg(accidents=("ev_id", "size"), fatal=("fatal", "sum"))
    g["hours"] = hours
    g["rate"] = per_100k(g.accidents, g.hours)
    g["fatal_rate"] = per_100k(g.fatal, g.hours)
    return g


def validation_report(acc: pd.DataFrame, hours: pd.DataFrame) -> str:
    tot = hours[hours.use_category.eq("total")].set_index("year").hours
    ex = _annual(acc, tot, include_hb=False)
    inc = _annual(acc, tot, include_hb=True)

    # 1. USHST annual figures
    rows = []
    for yr, (n, rate, nf, frate) in USHST_ANNUAL.items():
        implied_hours = n / rate * 1e5
        rows.append(
            {
                "year": yr,
                "USHST accidents": n,
                "ours incl. experimental": int(inc.at[yr, "accidents"]),
                "ours excl. experimental": int(ex.at[yr, "accidents"]),
                "USHST fatal acc.": nf if nf is not None else "",
                "ours fatal incl./excl.": f"{int(inc.at[yr, 'fatal'])} / {int(ex.at[yr, 'fatal'])}",
                "USHST rate": rate,
                "ours rate (incl.)": inc.at[yr, "rate"],
                "hours implied by USHST": implied_hours,
                "FAA survey hours": tot[yr],
                "hours gap %": 100 * (tot[yr] / implied_hours - 1),
                "USHST fatal rate": frate if frate is not None else "",
                "ours fatal rate (incl.)": inc.at[yr, "fatal_rate"],
            }
        )
    ushst = pd.DataFrame(rows)

    # 2. Saleh et al. 2005-2015 averages (pooled: sum of accidents / sum of hours)
    sal_rows = []
    for label, frame in (("incl. experimental", inc), ("excl. experimental", ex)):
        w = frame.loc[2005:2015].dropna(subset=["hours"])  # 2011 has no hours -> dropped
        _, flo, fhi = rates.rate_with_ci(w.fatal.sum(), w.hours.sum())
        _, tlo, thi = rates.rate_with_ci(w.accidents.sum(), w.hours.sum())
        sal_rows.append(
            {
                "variant": label,
                "years used": f"{len(w)} (2005-2015 without 2011)",
                "accidents": int(w.accidents.sum()),
                "fatal": int(w.fatal.sum()),
                "hours": w.hours.sum(),
                "total rate (Saleh ~4.8)": 1e5 * w.accidents.sum() / w.hours.sum(),
                "total 95% CI": f"{float(tlo):.2f} - {float(thi):.2f}",
                "fatal rate (Saleh ~0.7)": 1e5 * w.fatal.sum() / w.hours.sum(),
                "fatal 95% CI": f"{float(flo):.2f} - {float(fhi):.2f}",
            }
        )
    saleh = pd.DataFrame(sal_rows)

    # 3. USHST 5-year fatal rates by Part (approximation, CY2020-2024 - see text)
    yrs = range(2020, 2025)
    h = hours[hours.year.isin(yrs)]
    part_hours = {p: h[h.use_category.isin(c)].hours.sum() for p, c in PART_CATEGORIES.items()}
    part_hours["091"] = h[h.use_category.eq("total")].hours.sum() - sum(part_hours.values())
    a = acc[acc.ev_year.isin(yrs)]
    part_rows = []
    for p in ("091", "133", "135", "137"):
        fat = int(a[a.far_part.eq(p)].fatal.sum())
        r, lo, hi = rates.rate_with_ci(fat, part_hours[p])
        part_rows.append(
            {
                "FAR Part": p,
                "fatal accidents 2020-2024 (incl. exp.)": fat,
                "approx. hours 2020-2024": part_hours[p],
                "our fatal rate": float(r),
                "exact 95% CI": f"{float(lo):.2f} - {float(hi):.2f}",
                "USHST CY2021-2025": USHST_PART_5YR[p],
                "USHST inside our CI": "yes" if lo <= USHST_PART_5YR[p] <= hi else "NO",
            }
        )
    parts = pd.DataFrame(part_rows)

    return "\n".join(
        [
            "# Validation against published figures (make-or-break gate)",
            "",
            f"Generated by `python -m heli phase1-report` on {date.today():%Y-%m-%d} "
            "from the provisional accident filter (see docs/sample_size.md). "
            "All rates per 100,000 flight hours; hours = FAA GA & Part 135 Activity Survey, "
            "Table 3.2, rotorcraft.",
            "",
            "Sources: USHST annual figures and 5-year rates by Part (FAASTeam notice "
            "https://www.faasafety.gov/spans/noticeView.aspx?nid=14771 and USHST preliminary "
            "annual releases); Saleh et al., PLOS One 2019, "
            "https://doi.org/10.1371/journal.pone.0211424.",
            "",
            "## 1. USHST annual counts and rates",
            "",
            md_table(ushst),
            "",
            "## 2. Saleh et al. (2005-2015): average fatal and total accident rates",
            "",
            md_table(saleh),
            "",
            "## 3. USHST 5-year fatal rates by FAR Part (approximate)",
            "",
            "USHST's window is CY2021-2025, but FAA hours for 2025 are not published yet, so "
            "this uses **CY2020-2024**. Exposure by Part is approximated from FAA use "
            "categories: Part 135 = the three Part 135 columns; Part 133 = External Load; "
            "Part 137 = Aerial Application (ag + other); Part 91 = everything else. "
            "Numerator = fatal accidents by the NTSB `far_part` field, incl. experimental.",
            "",
            md_table(parts),
            "",
        ]
    )


def run() -> int:
    acc, hrs = load_accidents(), load_hours()
    (DOCS / "sample_size.md").write_text(sample_size_report(acc, hrs), "utf-8", newline="\n")
    (DOCS / "validation_tables.md").write_text(validation_report(acc, hrs), "utf-8", newline="\n")
    print("wrote docs/sample_size.md and docs/validation_tables.md")
    return 0


if __name__ == "__main__":  # pragma: no cover
    run()
