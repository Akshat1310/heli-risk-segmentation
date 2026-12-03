-- FAA rotorcraft hours by year x use category x engine type, with absolute standard
-- errors, and suppressed engine cells filled where arithmetic allows (decision D-007):
--   * piston and turbine both published  -> use them
--   * one suppressed ('*')               -> derived = category total - the other engine;
--                                           SE = sqrt(SE_total^2 + SE_other^2) (upper bound)
--   * both suppressed                    -> the whole category total goes to UNKNOWN
-- So, for every year and category, PISTON + TURBINE + UNKNOWN = the published total.
DROP TABLE IF EXISTS clean.faa_hours CASCADE;
CREATE TABLE clean.faa_hours AS
WITH
cells AS (
    SELECT
        year,
        use_category,
        engine_type,
        hours,
        hours * std_error_pct / 100.0 AS se_hours
    FROM raw.faa_hours_by_use
    WHERE use_category <> 'total'
),

-- one row per year x category with the three engine cells side by side
wide AS (
    SELECT
        year,
        use_category,
        MAX(hours) FILTER (WHERE engine_type = 'total') AS h_tot,
        MAX(se_hours) FILTER (WHERE engine_type = 'total') AS se_tot,
        MAX(hours) FILTER (WHERE engine_type = 'piston') AS h_pis,
        MAX(se_hours) FILTER (WHERE engine_type = 'piston') AS se_pis,
        MAX(hours) FILTER (WHERE engine_type = 'turbine') AS h_tur,
        MAX(se_hours) FILTER (WHERE engine_type = 'turbine') AS se_tur
    FROM cells
    GROUP BY year, use_category
),

filled AS (
    SELECT
        year,
        use_category,
        'PISTON' AS engine_type,
        CASE
            WHEN h_pis IS NOT NULL THEN h_pis
            WHEN h_tur IS NOT NULL THEN GREATEST(h_tot - h_tur, 0)
        END AS hours,
        CASE
            WHEN h_pis IS NOT NULL THEN se_pis
            WHEN h_tur IS NOT NULL THEN SQRT(se_tot ^ 2 + se_tur ^ 2)
        END AS se_hours,
        CASE
            WHEN h_pis IS NOT NULL THEN 'published'
            WHEN h_tur IS NOT NULL THEN 'derived: total - turbine'
        END AS hours_source
    FROM wide
    UNION ALL
    SELECT
        year,
        use_category,
        'TURBINE' AS engine_type,
        CASE
            WHEN h_tur IS NOT NULL THEN h_tur
            WHEN h_pis IS NOT NULL THEN GREATEST(h_tot - h_pis, 0)
        END AS hours,
        CASE
            WHEN h_tur IS NOT NULL THEN se_tur
            WHEN h_pis IS NOT NULL THEN SQRT(se_tot ^ 2 + se_pis ^ 2)
        END AS se_hours,
        CASE
            WHEN h_tur IS NOT NULL THEN 'published'
            WHEN h_pis IS NOT NULL THEN 'derived: total - piston'
        END AS hours_source
    FROM wide
    UNION ALL
    SELECT
        year,
        use_category,
        'UNKNOWN' AS engine_type,
        h_tot AS hours,
        se_tot AS se_hours,
        'published total; engine split suppressed by FAA' AS hours_source
    FROM wide
    WHERE h_pis IS NULL AND h_tur IS NULL
)

SELECT
    year,
    use_category,
    engine_type,
    hours,
    se_hours,
    se_hours ^ 2 AS var_hours,
    hours_source
FROM filled
WHERE hours IS NOT NULL;

ALTER TABLE clean.faa_hours ADD PRIMARY KEY (year, use_category, engine_type);
COMMENT ON TABLE clean.faa_hours IS
'FAA rotorcraft hours (Table 3.2) by year x use category x engine; suppressed engine cells '
'derived by subtraction (D-007). PISTON + TURBINE + UNKNOWN = published category total.';
COMMENT ON COLUMN clean.faa_hours.se_hours IS 'Standard error in hours (= hours x FAA % SE / 100).';
COMMENT ON COLUMN clean.faa_hours.var_hours IS
'Variance (se_hours squared); add variances to combine.';

-- All-mission annual exposure (Table 3.2 total and Table 3.3 public use).
DROP TABLE IF EXISTS clean.faa_hours_annual CASCADE;
CREATE TABLE clean.faa_hours_annual AS
WITH
tot AS (
    SELECT
        year,
        hours,
        hours * std_error_pct / 100.0 AS se_hours,
        derived
    FROM raw.faa_hours_by_use
    WHERE use_category = 'total' AND engine_type = 'total'
),

pub AS (
    SELECT
        year,
        hours,
        hours * std_error_pct / 100.0 AS se_hours
    FROM raw.faa_public_use_hours
    WHERE engine_type = 'total'
)

SELECT
    t.year,
    t.hours AS rotorcraft_hours,
    t.se_hours AS rotorcraft_se_hours,
    t.derived AS rotorcraft_total_derived,
    p.hours AS public_use_hours,
    p.se_hours AS public_use_se_hours,
    t.hours - p.hours AS civil_hours_excl_public_use,
    -- public use is a part of the total, so the two errors are not independent; summing
    -- variances is used as a simple, conservative (wider) approximation
    SQRT(t.se_hours ^ 2 + p.se_hours ^ 2) AS civil_se_hours
FROM tot AS t
LEFT JOIN pub AS p ON t.year = p.year;

ALTER TABLE clean.faa_hours_annual ADD PRIMARY KEY (year);
COMMENT ON TABLE clean.faa_hours_annual IS
'All-mission FAA rotorcraft hours per survey year, with public-use hours (Table 3.3, D-002). '
'No 2011 row: FAA did not run the survey.';
