"""Parse FAA GA & Part 135 Activity Survey Table 3.2 (hours by actual use) for rotorcraft.

Output: one tidy row per (year, engine_type, use_category) with
    hours           estimated hours flown (None if FAA suppressed the cell with '*')
    std_error_pct   FAA's relative standard error, in percent (None if not published)
    suppressed      True if FAA printed '*' (estimate too unreliable to publish)
    source_table    file + sheet + row, so every number can be traced back

Layouts differ by year (2005, 2006-2010, 2012-2015, 2016-2024), so the parser does not
rely on fixed cell positions. It finds the header rows, maps each header to a canonical
use category by its text, and finds the rotorcraft block by its row labels.

engine_type values: 'total', 'piston', 'turbine' ('turbine' = all turbine helicopters).
2005-2010 tables have no 'Rotorcraft: Total' row, so 'total' is derived there as
piston + turbine (flagged derived=True, SE combined assuming independent errors).
"""

from __future__ import annotations

import math
import re
import warnings
from pathlib import Path

import pandas as pd

from heli.config import RAW_DATA_DIR

FAA_DIR = RAW_DATA_DIR / "faa"

# Canonical use categories, in FAA's column order. ga_* = flown under general aviation
# rules (mostly Part 91), p135_* = on-demand Part 135 operations.
USE_CATEGORIES = [
    "total",
    "ga_personal",
    "ga_business",  # "Business" (to 2015) / "Business w/o crew" (2016+)
    "ga_corporate",  # "Corporate" (to 2015) / "Business w/ crew" (2016+)
    "ga_instructional",
    "ga_aerial_app_ag",  # "Aerial Apps" (to 2011) / "Aerial App Ag"
    "ga_aerial_obs",
    "ga_aerial_app_other",  # "Aerial Other" (to 2011) / "Aerial App Other"
    "ga_external_load",
    "ga_other_work",
    "ga_sightseeing",
    "ga_air_med",
    "ga_other",
    "p135_air_taxi",
    "p135_air_tours",
    "p135_air_med",
]


def _norm(text: str) -> str:
    """'Per- sonal' -> 'personal', 'Business w/ crew' -> 'business w/ crew'."""
    text = re.sub(r"(\w)-\s+(\w)", r"\1\2", text.lower())  # undo hyphenated line breaks
    return re.sub(r"\s+", " ", text).strip()


def _category(header: str, in_part135: bool) -> str | None:
    """Map one column header to a canonical category (None = not a data column)."""
    h = _norm(header)
    if not h:
        return None
    if "total" in h:
        # first 'total' column is the grand total; GA / Part 135 subtotals are skipped
        return "total" if not ("general aviation" in h and "personal" in h) else None
    rules = [
        ("air taxi", "p135_air_taxi"),
        ("air tour", "p135_air_tours"),
        ("air med", "p135_air_med" if in_part135 else "ga_air_med"),
        ("personal", "ga_personal"),
        ("w/o crew", "ga_business"),
        ("without paid crew", "ga_business"),  # CY2015 wording
        ("with paid crew", "ga_corporate"),  # CY2015 wording
        ("w/crew", "ga_corporate"),
        ("w/ crew", "ga_corporate"),
        ("corporate", "ga_corporate"),
        ("business", "ga_business"),
        ("instruc", "ga_instructional"),
        ("aerial app ag", "ga_aerial_app_ag"),
        ("aerial apps", "ga_aerial_app_ag"),
        ("aerial obs", "ga_aerial_obs"),
        ("aerial app other", "ga_aerial_app_other"),
        ("aerial other", "ga_aerial_app_other"),
        ("external load", "ga_external_load"),
        ("other work", "ga_other_work"),
        ("sight see", "ga_sightseeing"),
        ("other", "ga_other"),
    ]
    for key, cat in rules:
        if key in h:
            return cat
    return None


def _column_map(df: pd.DataFrame, first_data_row: int) -> dict[int, str]:
    """{column index: canonical category} built from the header rows."""
    headers = (
        df.iloc[:first_data_row, :]
        .fillna("")
        .astype(str)
        .agg(" ".join)  # join header cells top-to-bottom for each column
    )
    # 2005-2015 put the table title into a header cell; drop it so it is not matched
    headers = headers.str.replace(
        r"\d{4} GENERAL AVIATION AND (AIR TAXI|PART 135)\s+TOTAL HOURS FLOWN BY ACTUAL USE "
        r"BY AIRCRAFT TYPE",
        " ",
        regex=True,
        flags=re.IGNORECASE,
    )
    mapping: dict[int, str] = {}
    in_part135 = False
    for col, text in headers.items():
        if col == 0:
            continue
        h = _norm(text)
        if "part 135" in h or "air taxi" in h:
            in_part135 = True
        if "part 135 total" in h or (
            "general aviation use total" in h and "total" in mapping.values()
        ):
            continue  # subtotal columns (2024 layout): skip, we keep only the grand total
        cat = _category(text, in_part135)
        if cat == "total" and "total" in mapping.values():
            continue
        if cat and cat not in mapping.values():
            mapping[col] = cat
    return mapping


# Year-specific fixes for FAA file errors. Each is proven by arithmetic, not guessed:
# CY2023 Table 3.2 has 16 header labels over 18 data columns (headers are shifted).
# The true order matches CY2024: Total | 12 GA uses | GA subtotal | Air Taxi | Air Tours |
# Air Med | Part 135 subtotal. Check (rotorcraft): the 12 GA cells sum to 2,006,498 = col 14;
# 171,913 + 93,970 + 634,409 = 900,292 = col 18; 2,006,498 + 900,292 = 2,906,790 = col 1.
COLUMN_OVERRIDES: dict[int, dict[int, str]] = {
    2023: {
        1: "total",
        **{i + 2: cat for i, cat in enumerate(USE_CATEGORIES[1:13])},  # cols 2-13: GA uses
        15: "p135_air_taxi",
        16: "p135_air_tours",
        17: "p135_air_med",
    }
}

# parts must add up to the published total within this tolerance (FAA rounds to whole hours)
SUM_TOLERANCE_PCT = 0.01


def _num(v) -> tuple[float | None, bool]:
    """Cell -> (value, suppressed). '*' means FAA suppressed the estimate."""
    if isinstance(v, str):
        s = v.strip()
        if s == "*":
            return None, True
        if s in ("", "-", "--"):
            return None, False
        return float(s.replace(",", "")), False
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None, False
    return float(v), False


ENGINE_LABELS = {
    "rotorcraft: total": "total",
    "rotocraft: total": "total",  # FAA typo in the CY2005 file
    "piston": "piston",
    "turbine: total": "turbine",
}


def parse_year(path: Path, year: int) -> pd.DataFrame:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        df = pd.read_excel(path, sheet_name="3.2", header=None, dtype=object)
    labels = df[0].fillna("").astype(str).str.strip()
    first_data_row = int(labels.index[labels.str.contains("Fixed Wing", case=False)][0])
    colmap = COLUMN_OVERRIDES.get(year) or _column_map(df, first_data_row)
    missing = set(USE_CATEGORIES) - set(colmap.values())
    if missing:
        raise ValueError(f"{path.name}: could not find columns for {sorted(missing)}")

    # rotorcraft section: from the 'Rotorcraft' row to the next section header
    start = int(labels.index[labels.str.fullmatch(r"(?i)rotorcraft")][0])
    nxt = labels.index[
        (labels.index > start) & labels.str.match(r"(?i)(other aircraft|experimental)")
    ]
    end = int(nxt[0]) if len(nxt) else len(df)

    rows = []
    engine = None
    for i in range(start, end):
        lab = labels.iloc[i].lower()
        if lab and not lab.startswith(("est. total hours", "% std")):
            # any block label: a known engine type, or something we do not use
            # (e.g. '1 Eng: Turbine' sub-split) -> stop collecting the previous block
            engine = ENGINE_LABELS.get(lab)
            continue
        if engine and lab.startswith("est. total hours"):
            se_row = df.iloc[i + 1]
            if not str(se_row[0]).lower().startswith("% std"):
                raise ValueError(f"{path.name} row {i + 2}: expected '% Std. Error' row")
            for col, cat in colmap.items():
                hours, supp = _num(df.iat[i, col])
                se, se_supp = _num(se_row[col])
                rows.append(
                    {
                        "year": year,
                        "engine_type": engine,
                        "use_category": cat,
                        "hours": hours,
                        "std_error_pct": se,
                        "suppressed": supp,
                        "derived": False,
                        "source_table": f"{path.name}!3.2 row {i + 1}",
                    }
                )
    out = pd.DataFrame(rows)
    found = set(out.engine_type) if len(out) else set()
    if not {"piston", "turbine"} <= found:
        raise ValueError(f"{path.name}: rotorcraft piston/turbine rows not found ({found})")
    if "total" not in found:
        out = pd.concat([out, _derive_total(out, year)], ignore_index=True)
    _check_sums(out, path.name)
    return out


def _check_sums(df: pd.DataFrame, name: str) -> None:
    """Fail loudly if the use categories do not add up to the total (column mix-up)."""
    for engine, g in df.groupby("engine_type"):
        g = g.set_index("use_category")
        total = g.at["total", "hours"]
        parts = g.loc[USE_CATEGORIES[1:]]
        if total is None or parts.suppressed.any():
            continue  # cannot check when FAA suppressed a cell
        diff = abs(parts.hours.sum() / total - 1) * 100
        if diff > SUM_TOLERANCE_PCT:
            raise ValueError(
                f"{name} {engine}: uses sum to {parts.hours.sum():,.0f} but total is "
                f"{total:,.0f} ({diff:.2f}% off) - check the column mapping"
            )


def _derive_total(df: pd.DataFrame, year: int) -> pd.DataFrame:
    """total = piston + turbine; SE(total) = sqrt(SE_p^2 + SE_t^2) in absolute terms."""
    p = df[df.engine_type.eq("piston")].set_index("use_category")
    t = df[df.engine_type.eq("turbine")].set_index("use_category")
    rows = []
    for cat in USE_CATEGORIES:
        hp, ht = p.at[cat, "hours"], t.at[cat, "hours"]
        supp = bool(p.at[cat, "suppressed"] or t.at[cat, "suppressed"])
        hours = None if (supp or hp is None or ht is None) else hp + ht
        se = None
        if hours:
            var = sum(
                ((h or 0) * (s or 0) / 100) ** 2
                for h, s in ((hp, p.at[cat, "std_error_pct"]), (ht, t.at[cat, "std_error_pct"]))
            )
            se = 100 * math.sqrt(var) / hours
        rows.append(
            {
                "year": year,
                "engine_type": "total",
                "use_category": cat,
                "hours": hours,
                "std_error_pct": se,
                "suppressed": supp,
                "derived": True,
                "source_table": "derived: piston + turbine",
            }
        )
    return pd.DataFrame(rows)


def parse_all() -> pd.DataFrame:
    frames = []
    for path in sorted(FAA_DIR.glob("cy*_ch3.*")):
        year = int(re.search(r"cy(\d{4})", path.name).group(1))
        frames.append(parse_year(path, year))
    return pd.concat(frames, ignore_index=True)


# --------------------------------------------------------------------------- Table 3.3
# Public-use rotorcraft hours (decision D-002). Layouts:
#   2005-2015: rows 'Piston', '1 Eng: Turbine', 'Multi-Eng: Turbine' (no subtotals);
#              hours and SE sit in the two columns under the 'Public Use' header.
#   2016-2024: the same rows plus 'Turbine: Total' and 'Rotorcraft: Total'.
# Missing subtotals are derived (turbine = 1-eng + multi-eng; total = piston + turbine)
# with standard errors combined assuming independent errors, as in _derive_total.
PUBLIC_USE_ROWS = {
    "piston": "piston",
    "1 eng: turbine": "turbine_1eng",
    "multi-eng: turbine": "turbine_multi",
    "turbine: total": "turbine",
    "rotorcraft: total": "total",
    "rotocraft: total": "total",
}


def _combine(parts: list[tuple[float, float | None]]) -> tuple[float, float | None]:
    """[(hours, se_pct), ...] -> (sum of hours, se_pct of the sum), independent errors."""
    hours = sum(h for h, _ in parts)
    if any(s is None for _, s in parts):
        return hours, None
    var = sum((h * s / 100) ** 2 for h, s in parts)
    return hours, 100 * math.sqrt(var) / hours


def parse_public_use_year(path: Path, year: int) -> pd.DataFrame:
    """Rotorcraft public-use hours (+ SE %) by engine type from Table 3.3 of one year."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        df = pd.read_excel(path, sheet_name="3.3", header=None, dtype=object)
    labels = df[0].fillna("").astype(str).str.strip()

    # the hours column is the first column whose header text mentions 'Public Use'
    header = df.iloc[:12].fillna("").astype(str)
    cols = [c for c in df.columns if c and header[c].str.contains("Public Use").any()]
    if not cols:
        raise ValueError(f"{path.name}: no 'Public Use' column in Table 3.3")
    h_col, se_col = cols[0], cols[0] + 1

    start = int(labels.index[labels.str.fullmatch(r"(?i)rotorcraft")][0])
    nxt = labels.index[(labels.index > start) & labels.str.match(r"(?i)other aircraft")]
    end = int(nxt[0]) if len(nxt) else len(df)

    found: dict[str, tuple[float, float | None, int]] = {}
    for i in range(start + 1, end):
        key = PUBLIC_USE_ROWS.get(labels.iloc[i].lower())
        if key:
            hours, supp = _num(df.iat[i, h_col])
            se, _ = _num(df.iat[i, se_col])
            if supp or hours is None:
                raise ValueError(f"{path.name} row {i + 1}: public-use hours suppressed/blank")
            found[key] = (hours, se, i + 1)

    rows = []
    for key, (hours, se, r) in found.items():
        if key in ("piston", "turbine", "total"):
            rows.append((key, hours, se, False, f"{path.name}!3.3 row {r}"))
    have = {r[0] for r in rows}
    if "turbine" not in have:
        (h1, s1, _), (h2, s2, _) = found["turbine_1eng"], found["turbine_multi"]
        h, s = _combine([(h1, s1), (h2, s2)])
        rows.append(("turbine", h, s, True, "derived: 1-eng + multi-eng turbine"))
    if "total" not in have:
        p = next(r for r in rows if r[0] == "piston")
        t = next(r for r in rows if r[0] == "turbine")
        h, s = _combine([(p[1], p[2]), (t[1], t[2])])
        rows.append(("total", h, s, True, "derived: piston + turbine"))
    out = pd.DataFrame(
        rows, columns=["engine_type", "hours", "std_error_pct", "derived", "source_table"]
    )
    out.insert(0, "year", year)
    # internal consistency: published total must equal piston + turbine (FAA rounding only)
    g = out.set_index("engine_type").hours
    if abs(g["piston"] + g["turbine"] - g["total"]) > max(5.0, 1e-4 * g["total"]):
        raise ValueError(f"{path.name}: public-use piston + turbine != total")
    return out.sort_values("engine_type").reset_index(drop=True)


def parse_public_use_all() -> pd.DataFrame:
    frames = []
    for path in sorted(FAA_DIR.glob("cy*_ch3.*")):
        year = int(re.search(r"cy(\d{4})", path.name).group(1))
        frames.append(parse_public_use_year(path, year))
    return pd.concat(frames, ignore_index=True)
