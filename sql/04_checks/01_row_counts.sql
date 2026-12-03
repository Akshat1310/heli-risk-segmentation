-- Row counts by stage. Each check returns: check_name, n_bad, max_allowed, detail.
-- A check fails when n_bad > max_allowed; a failure stops `python -m heli all`.
WITH
counts AS (
    SELECT
        (SELECT COUNT(*) FROM clean.heli_accident) AS n_clean,
        (SELECT COUNT(*) FROM mart.fact_accident) AS n_fact,
        (
            SELECT COUNT(*) FROM clean.heli_accident
            WHERE in_rate_scope
        ) AS n_rate,
        (
            SELECT COUNT(*) FROM clean.heli_scope_base
            WHERE ev_year BETWEEN 2008 AND 2024
        ) AS n_base,
        (SELECT COUNT(*) FROM clean.heli_accident_prelim) AS n_prelim,
        (
            SELECT COUNT(*) FROM clean.heli_scope_base
            WHERE ev_year >= 2025
        ) AS n_base_prelim,
        (SELECT COUNT(*) FROM clean.heli_accident_2005_2007) AS n_0507
)

SELECT
    'clean.heli_accident = fact_accident rows' AS check_name,
    ABS(n_clean - n_fact) AS n_bad,
    0 AS max_allowed,
    n_clean || ' clean vs ' || n_fact || ' fact' AS detail
FROM counts
UNION ALL
SELECT
    'clean.heli_accident = filtered base rows' AS check_name,
    ABS(n_clean - n_base) AS n_bad,
    0 AS max_allowed,
    n_clean || ' clean vs ' || n_base || ' base (2008-2024)' AS detail
FROM counts
UNION ALL
SELECT
    'prelim table = base rows 2025+' AS check_name,
    ABS(n_prelim - n_base_prelim) AS n_bad,
    0 AS max_allowed,
    n_prelim || ' vs ' || n_base_prelim AS detail
FROM counts
UNION ALL
-- Phase 1 gate figure (docs/sample_size.md): 1,945 accidents excl. experimental.
-- Rows can only change if the NTSB snapshot or a rule changes, which must be noticed.
SELECT
    'rate-scope accidents 2008-2024 = 1,945 (gate)' AS check_name,
    ABS(n_rate - 1945) AS n_bad,
    0 AS max_allowed,
    n_rate || ' rows; Phase 1 gate approved 1,945' AS detail
FROM counts
UNION ALL
-- plausibility: USHST reports ~120 accidents/year, so 17 years ~ 1,700-2,600
SELECT
    'accidents 2008-2024 plausible (1,700-2,600)' AS check_name,
    CASE WHEN n_clean BETWEEN 1700 AND 2600 THEN 0 ELSE 1 END AS n_bad,
    0 AS max_allowed,
    n_clean || ' rows' AS detail
FROM counts
UNION ALL
SELECT
    '2005-2007 accidents plausible (400-650)' AS check_name,
    CASE WHEN n_0507 BETWEEN 400 AND 650 THEN 0 ELSE 1 END AS n_bad,
    0 AS max_allowed,
    n_0507 || ' rows' AS detail
FROM counts;
