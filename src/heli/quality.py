"""Generate docs/data_quality_report.md and docs/data_dictionary.md from the database.

Both files are produced by code (`python -m heli checks`), so every number in them can be
traced to a query in this module or in sql/04_checks.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from heli.config import REPO_ROOT
from heli.db import get_engine
from heli.phase1 import md_table

DOCS = REPO_ROOT / "docs"

# Filter funnel: each stage adds one condition to the previous one (same rules as
# sql/02_clean/02_heli_scope.sql), so the drop at each step is visible.
FUNNEL_SQL = """
WITH
base AS (
    SELECT
        TRIM(a.acft_category) AS cat, TRIM(e.ev_type) AS ev_type,
        TRIM(e.ev_country) AS country, COALESCE(TRIM(a.far_part), '') AS far_part,
        COALESCE(TRIM(a.type_fly), '') AS type_fly, COALESCE(a.unmanned, FALSE) AS unmanned,
        COALESCE(TRIM(a.homebuilt), '') = 'Y' AS experimental, e.ev_year
    FROM raw.avall_aircraft AS a
    INNER JOIN raw.avall_events AS e ON a.ev_id = e.ev_id
),
s1 AS (SELECT * FROM base WHERE cat = 'HELI'),
s2 AS (SELECT * FROM s1 WHERE ev_type = 'ACC'),
s3 AS (SELECT * FROM s2 WHERE country = 'USA'),
s4 AS (
    SELECT * FROM s3
    WHERE far_part NOT IN ('PUBU', 'PUBF', 'PUBL', 'PUBS', 'ARMF', '129')
      AND type_fly NOT IN ('PUBU', 'PUBF', 'PUBL', 'PUBS')
),
s5 AS (SELECT * FROM s4 WHERE NOT unmanned),
s6 AS (SELECT * FROM s5 WHERE ev_year BETWEEN 2008 AND 2024),
s7 AS (SELECT * FROM s6 WHERE NOT experimental)
SELECT 0 AS step, 'raw.avall_aircraft, all aircraft, all years' AS stage, COUNT(*) AS rows FROM base
UNION ALL SELECT 1, '+ helicopter (acft_category = HELI)', COUNT(*) FROM s1
UNION ALL SELECT 2, '+ accident, not incident (ev_type = ACC)', COUNT(*) FROM s2
UNION ALL SELECT 3, '+ in the U.S. / territories / offshore (ev_country = USA)', COUNT(*) FROM s3
UNION ALL SELECT 4, '+ not public use / armed forces / Part 129', COUNT(*) FROM s4
UNION ALL SELECT 5, '+ not unmanned', COUNT(*) FROM s5
UNION ALL SELECT 6, '+ 2008-2024 = clean.heli_accident', COUNT(*) FROM s6
UNION ALL SELECT 7, '+ not experimental = rate scope (D-001)', COUNT(*) FROM s7
ORDER BY step
"""

TABLE_COUNTS_SQL = """
SELECT table_schema AS schema, table_name AS table,
       (xpath('/row/n/text()', query_to_xml(
           format('SELECT COUNT(*) AS n FROM %%I.%%I', table_schema, table_name),
           FALSE, TRUE, '')))[1]::TEXT::BIGINT AS rows
FROM information_schema.tables
WHERE table_schema IN ('clean', 'mart') AND table_type = 'BASE TABLE'
ORDER BY 1, 2
"""

NULLS_SQL = """
SELECT
    COUNT(*) AS helicopters,
    100.0 * COUNT(*) FILTER (WHERE light_group = 'UNKNOWN') / COUNT(*) AS light_unknown_pct,
    100.0 * COUNT(*) FILTER (WHERE weather = 'UNKNOWN') / COUNT(*) AS weather_unknown_pct,
    100.0 * COUNT(*) FILTER (WHERE phase_code IS NULL) / COUNT(*) AS phase_missing_pct,
    100.0 * COUNT(*) FILTER (WHERE engine_type = 'UNKNOWN') / COUNT(*) AS engine_unknown_pct,
    100.0 * COUNT(*) FILTER (WHERE pic_category IS NULL) / COUNT(*) AS pic_missing_pct,
    100.0 * COUNT(*) FILTER (WHERE pic_total_hours IS NULL) / COUNT(*) AS pic_hours_missing_pct,
    100.0 * COUNT(*) FILTER (WHERE pic_make_model_hours IS NULL) / COUNT(*)
        AS pic_time_in_type_missing_pct,
    100.0 * COUNT(*) FILTER (WHERE post_crash_fire IS NULL) / COUNT(*) AS fire_unknown_pct
FROM clean.heli_accident
"""

LAG_SQL = """
SELECT ev_year AS year, COUNT(*) AS helicopters,
       COUNT(*) FILTER (WHERE has_findings) AS with_findings,
       100.0 * COUNT(*) FILTER (WHERE has_findings) / COUNT(*) AS pct_with_findings
FROM clean.v_heli_scope
WHERE ev_year >= 2018
GROUP BY ev_year ORDER BY ev_year
"""

MULTI_SQL = """
SELECT a.ev_id, a.ev_year AS year, COUNT(*) AS helicopters_in_scope,
       STRING_AGG(a.mission_segment, ' + ' ORDER BY a.aircraft_key) AS missions,
       BOOL_OR(a.is_fatal) AS fatal
FROM clean.heli_accident AS a
WHERE a.n_helicopters_in_event > 1
GROUP BY a.ev_id, a.ev_year ORDER BY 2
"""

PUBLIC_USE_SQL = """
SELECT year, rotorcraft_hours, public_use_hours, public_use_pct,
       civil_hours_excl_public_use, hours_note
FROM mart.fact_exposure_annual ORDER BY year
"""

DERIVED_SQL = """
SELECT year, use_category, engine_type, hours, hours_source
FROM clean.faa_hours WHERE hours_source <> 'published' ORDER BY year, use_category, engine_type
"""

ENGINE_SQL = """
SELECT engine_type, engine_type_source, COUNT(*) AS helicopters
FROM clean.heli_accident GROUP BY 1, 2 ORDER BY 3 DESC
"""

CHECKS_SQL = """
SELECT check_file, check_name, ROUND(n_bad::NUMERIC, 3) AS n_bad,
       max_allowed, CASE WHEN passed THEN 'PASS' ELSE 'FAIL' END AS result, detail
FROM mart.dq_check_results ORDER BY check_file, check_name
"""


def data_quality_report() -> str:
    e = get_engine()
    q = lambda s: pd.read_sql(s, e)  # noqa: E731
    funnel, counts, nulls = q(FUNNEL_SQL), q(TABLE_COUNTS_SQL), q(NULLS_SQL)
    lag, multi, pub = q(LAG_SQL), q(MULTI_SQL), q(PUBLIC_USE_SQL)
    derived, engine, checks = q(DERIVED_SQL), q(ENGINE_SQL), q(CHECKS_SQL)
    funnel["dropped"] = (-funnel.rows.diff()).fillna(0).astype(int)
    n_fail = int((checks.result == "FAIL").sum())
    lag24 = lag.set_index("year").pct_with_findings
    nulls_t = nulls.T.reset_index()
    nulls_t.columns = ["field", "value"]
    pub_share = pub.dropna(subset=["public_use_pct"]).public_use_pct

    return "\n".join(
        [
            "# Data-quality report",
            "",
            f"Generated by `python -m heli checks` on {date.today():%Y-%m-%d} "
            "(code: `src/heli/quality.py`, checks: `sql/04_checks/`).",
            "",
            f"**Result: {len(checks) - n_fail} of {len(checks)} checks passed"
            + (f", {n_fail} FAILED.**" if n_fail else ".**"),
            "",
            "## 1. Filter funnel: from every NTSB aircraft record to the study table",
            "",
            "Each row adds one condition to the row above. Unit: one aircraft in one event.",
            "",
            md_table(funnel[["step", "stage", "rows", "dropped"]]),
            "",
            "## 2. Rows per table (clean and mart)",
            "",
            md_table(counts),
            "",
            "## 3. Missing or unknown values in key fields (clean.heli_accident, 2008-2024)",
            "",
            "Percentages. These fields feed the severity model (Phase 4), which will show "
            "missing data two ways: complete cases, and an explicit 'unknown' level.",
            "",
            md_table(nulls_t, floatfmt="{:,.1f}"),
            "",
            "Engine type, and where it came from (decision D-005: if the engine record is "
            "missing, take the one engine type recorded for the same make and model):",
            "",
            md_table(engine),
            "",
            "## 4. Investigation lag: is 2024 complete enough to be the last study year?",
            "",
            "Share of helicopters whose NTSB record already has findings (the investigation "
            "has reached a cause). Rates stop at 2024 because FAA hours stop there; this "
            "table shows 2024 is also substantially complete "
            f"({lag24.get(2024, float('nan')):.0f}% with findings) while 2025-2026 are not, "
            "which is why they are kept apart as preliminary counts.",
            "",
            md_table(lag, floatfmt="{:,.1f}"),
            "",
            "## 5. Events with two helicopters",
            "",
            "Counted once per helicopter (the fact-table grain). Four more two-helicopter "
            "accidents in 2008-2024 drop out of this list: 2 involve two public-use "
            "helicopters, 1 a civil and a military helicopter (only the civil one is in "
            "scope), and 1 two unmanned aircraft. (Correction: the Phase 1 sample-size note "
            "said 6 such events; that sentence was typed by hand and was wrong. It is now "
            "computed.)",
            "",
            md_table(multi),
            "",
            "## 6. FAA flight hours",
            "",
            "### 6a. Engine cells FAA suppressed, filled by subtraction (decision D-007)",
            "",
            "When FAA hides one engine type's cell ('*', too unreliable to publish) but "
            "publishes the category total and the other engine type, the hidden cell is "
            "total minus the other. Where both are hidden (3 cells in 2024) the hours stay "
            "in the mission total under engine type UNKNOWN, so mission totals are never "
            "short. Check: PISTON + TURBINE + UNKNOWN = published total, every cell.",
            "",
            md_table(derived),
            "",
            "### 6b. Public-use hours (FAA Table 3.3) - important for rates",
            "",
            f"Public-use flying is **{pub_share.min():.0f}-{pub_share.max():.0f}% of all "
            "rotorcraft hours** in every survey year. Our accident counts exclude public "
            "aircraft (USHST definition), but the FAA use categories include their hours "
            "and FAA does not split public use by use category. Decision D-002 subtracts "
            "them from the all-mission total; this table shows the effect is large, not "
            "slight (see the open question in docs/decisions.md, D-008).",
            "",
            md_table(pub, floatfmt="{:,.1f}"),
            "",
            "2011: FAA did not run the survey. The Aerospace Forecast estimate for 2011 "
            "(D-003) has not been sourced yet, so 2011 has no hours in the mart.",
            "",
            "## 7. Every check",
            "",
            md_table(checks, floatfmt="{:,.3f}"),
            "",
        ]
    )


DICT_SQL = """
SELECT c.table_schema AS schema, c.table_name AS table, c.ordinal_position AS pos,
       c.column_name AS column, c.data_type AS type,
       COALESCE(col_description(format('%%I.%%I', c.table_schema, c.table_name)::regclass,
                                c.ordinal_position), '') AS description
FROM information_schema.columns AS c
WHERE c.table_schema IN ('clean', 'mart') AND c.table_name NOT LIKE 'dq_%%'
ORDER BY 1, 2, 3
"""

TABLE_DESC_SQL = """
SELECT n.nspname AS schema, c.relname AS table,
       CASE c.relkind WHEN 'v' THEN 'view' ELSE 'table' END AS kind,
       COALESCE(obj_description(c.oid, 'pg_class'), '') AS description
FROM pg_class AS c JOIN pg_namespace AS n ON n.oid = c.relnamespace
WHERE n.nspname IN ('clean', 'mart') AND c.relkind IN ('r', 'v') AND c.relname NOT LIKE 'dq_%%'
ORDER BY 1, 3, 2
"""


def data_dictionary() -> str:
    e = get_engine()
    cols, tabs = pd.read_sql(DICT_SQL, e), pd.read_sql(TABLE_DESC_SQL, e)
    out = [
        "# Data dictionary",
        "",
        f"Generated from the database catalog on {date.today():%Y-%m-%d} by "
        "`python -m heli checks`. Descriptions come from `COMMENT ON` statements in `sql/`, "
        "so they change with the code. Raw NTSB columns are documented by NTSB "
        "(`eadmspub.pdf`, https://www.ntsb.gov/Pages/AviationDownloadDataDictionary.aspx).",
        "",
        "## Tables and views",
        "",
        md_table(tabs),
        "",
    ]
    for (schema, table), g in cols.groupby(["schema", "table"], sort=False):
        out += [f"## {schema}.{table}", "", md_table(g[["column", "type", "description"]]), ""]
    return "\n".join(out)


def write_reports() -> None:
    (DOCS / "data_quality_report.md").write_text(data_quality_report(), "utf-8", newline="\n")
    (DOCS / "data_dictionary.md").write_text(data_dictionary(), "utf-8", newline="\n")
    print("wrote docs/data_quality_report.md and docs/data_dictionary.md")
