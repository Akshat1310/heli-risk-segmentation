"""Mission crosswalk: NTSB codes -> mission segment -> FAA survey use categories.

The rules live in reference/mission_crosswalk.csv (hand-reviewed). Each rule matches on
far_part, type_fly, air_medical, site_seeing ('*' = any value). Rules are tried in
rule_order and the FIRST match wins, so specific rules (e.g. air-medical flag) come before
general ones (e.g. Part 135). Anything that matches no rule is 'UNMAPPED'.
"""

from __future__ import annotations

import pandas as pd

from heli.config import REFERENCE_DIR

CROSSWALK_CSV = REFERENCE_DIR / "mission_crosswalk.csv"
MATCH_COLS = ["far_part", "type_fly", "air_medical", "site_seeing"]
UNMAPPED = "UNMAPPED"


def load_rules() -> pd.DataFrame:
    rules = pd.read_csv(CROSSWALK_CSV, dtype=str, keep_default_na=False)
    rules["rule_order"] = rules["rule_order"].astype(int)
    return rules.sort_values("rule_order").reset_index(drop=True)


def validate(rules: pd.DataFrame) -> list[str]:
    """Return a list of problems (empty list = OK)."""
    problems = []
    if rules.rule_order.duplicated().any():
        problems.append("duplicate rule_order values")
    if rules.duplicated(MATCH_COLS).any():
        problems.append("two rules have identical match keys (the later one can never fire)")
    if (rules.rationale.str.strip() == "").any():
        problems.append("every rule needs a rationale")
    # one segment must always mean the same set of FAA categories
    per_segment = rules.groupby("mission_segment").faa_use_categories.nunique()
    bad = per_segment[per_segment > 1].index.tolist()
    if bad:
        problems.append(f"segments mapped to different FAA categories in different rules: {bad}")
    return problems


def segment_categories(rules: pd.DataFrame) -> dict[str, list[str]]:
    """{mission_segment: [FAA use categories whose hours form its denominator]}."""
    first = rules.drop_duplicates("mission_segment")
    return {r.mission_segment: r.faa_use_categories.split("|") for r in first.itertuples()}


def apply(df: pd.DataFrame, rules: pd.DataFrame | None = None) -> pd.DataFrame:
    """Add columns mission_segment and crosswalk_rule to a frame with the MATCH_COLS.

    Input values are compared after trimming; missing values never match a specific code
    (only '*').
    """
    rules = load_rules() if rules is None else rules
    keys = df[MATCH_COLS].apply(lambda s: s.fillna("").astype(str).str.strip())
    segment = pd.Series(UNMAPPED, index=df.index, dtype=object)
    rule_no = pd.Series(pd.NA, index=df.index, dtype="Int64")
    open_rows = pd.Series(True, index=df.index)
    for r in rules.itertuples():
        hit = open_rows.copy()
        for col in MATCH_COLS:
            want = getattr(r, col)
            if want != "*":
                hit &= keys[col].eq(want)
        segment[hit] = r.mission_segment
        rule_no[hit] = r.rule_order
        open_rows &= ~hit
    return df.assign(mission_segment=segment, crosswalk_rule=rule_no)
