-- Code validity against the NTSB code tables, and null shares of key fields.
WITH
dict AS (
    SELECT
        LOWER("column") AS col,
        TRIM(code_iaids) AS code
    FROM raw.avall_eadmspub_datadictionary
    WHERE code_iaids IS NOT NULL
),

a AS (SELECT * FROM clean.heli_accident)

SELECT
    'unmapped mission share %' AS check_name,
    100.0 * COUNT(*) FILTER (WHERE mission_segment = 'UNMAPPED') / COUNT(*) AS n_bad,
    10 AS max_allowed,
    'target < 10% (project rule)' AS detail
FROM a
UNION ALL
SELECT
    'light_cond codes not in NTSB code table' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'invalid codes' AS detail
FROM a
WHERE
    light_cond IS NOT NULL
    AND light_cond NOT IN (
        SELECT d.code FROM dict AS d
        WHERE d.col = 'light_cond'
    )
UNION ALL
SELECT
    'damage codes not in NTSB code table' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'invalid codes' AS detail
FROM a
WHERE
    damage IS NOT NULL AND damage NOT IN (
        SELECT d.code FROM dict AS d
        WHERE d.col = 'damage'
    )
UNION ALL
SELECT
    'phase codes not in reference/phase_groups.csv' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'add the code to the reference file' AS detail
FROM clean.heli_sequence
WHERE phase_group IS NULL
UNION ALL
SELECT
    'occurrence codes not in reference/occurrence_groups.csv' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'add the code to the reference file' AS detail
FROM clean.heli_sequence
WHERE event_group IS NULL
UNION ALL
SELECT
    'null ev_date / ev_year / fatal flag' AS check_name,
    COUNT(*) FILTER (WHERE ev_date IS NULL OR ev_year IS NULL OR is_fatal IS NULL) AS n_bad,
    0 AS max_allowed,
    'key fields must be complete' AS detail
FROM a
UNION ALL
SELECT
    'engine type unknown share %' AS check_name,
    100.0 * COUNT(*) FILTER (WHERE engine_type = 'UNKNOWN') / COUNT(*) AS n_bad,
    5 AS max_allowed,
    COUNT(*) FILTER (WHERE engine_type = 'UNKNOWN') || ' helicopters' AS detail
FROM a
UNION ALL
SELECT
    'light or weather unknown share %' AS check_name,
    100.0 * COUNT(*) FILTER (WHERE light_group = 'UNKNOWN' OR weather = 'UNKNOWN')
    / COUNT(*) AS n_bad,
    5 AS max_allowed,
    'severity-model covariates' AS detail
FROM a
UNION ALL
SELECT
    'PIC total hours missing share %' AS check_name,
    100.0 * COUNT(*) FILTER (WHERE pic_total_hours IS NULL) / COUNT(*) AS n_bad,
    10 AS max_allowed,
    'severity-model covariate' AS detail
FROM a
UNION ALL
SELECT
    'PIC time-in-type missing share %' AS check_name,
    100.0 * COUNT(*) FILTER (WHERE pic_make_model_hours IS NULL) / COUNT(*) AS n_bad,
    15 AS max_allowed,
    'severity-model covariate' AS detail
FROM a
UNION ALL
SELECT
    'PIC time-in-type > total hours' AS check_name,
    COUNT(*) FILTER (WHERE pic_make_model_hours > pic_total_hours) AS n_bad,
    15 AS max_allowed,
    'inconsistent NTSB entries (kept, flagged)' AS detail
FROM a;
