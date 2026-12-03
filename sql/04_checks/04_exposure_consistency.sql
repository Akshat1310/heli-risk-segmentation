-- FAA hours and cross-field consistency.
WITH
expo_year AS (
    SELECT
        year,
        SUM(hours) AS hours
    FROM mart.fact_exposure
    GROUP BY year
)

-- every FAA hour is used exactly once: segment hours add up to the published total
SELECT
    'mission hours sum to FAA rotorcraft total (max % gap)' AS check_name,
    MAX(ABS(100.0 * e.hours / a.rotorcraft_hours - 100)) AS n_bad,
    0.05 AS max_allowed,
    'largest gap across years, %' AS detail
FROM expo_year AS e
INNER JOIN clean.faa_hours_annual AS a ON e.year = a.year
UNION ALL
SELECT
    'study years without FAA mission hours' AS check_name,
    COUNT(*) FILTER (WHERE NOT y.has_faa_use_split) AS n_bad,
    1 AS max_allowed,
    'only 2011 may be missing (no FAA survey)' AS detail
FROM mart.dim_year AS y
WHERE y.in_study_period
UNION ALL
SELECT
    'negative exposure cells' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'hours must be >= 0 (FAA publishes some true zeros, e.g. piston air medical)' AS detail
FROM mart.fact_exposure
WHERE hours < 0
UNION ALL
-- an accident in a mission x engine cell with zero FAA hours cannot have a rate: it points
-- to a crosswalk or engine-type mismatch, so it is counted and reported
SELECT
    'rate-scope accidents in zero-hour mission x engine cells' AS check_name,
    COUNT(*) AS n_bad,
    10 AS max_allowed,
    'e.g. piston air-medical accident in a year with 0 piston air-med hours' AS detail
FROM mart.fact_accident AS f
INNER JOIN mart.fact_exposure AS e
    ON
        f.year = e.year
        AND f.mission_key = e.mission_key
        AND f.engine_type_key = e.engine_type_key
WHERE f.in_rate_scope AND e.hours = 0
UNION ALL
SELECT
    'public-use hours missing for a survey year' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'Table 3.3 must cover every survey year (D-002)' AS detail
FROM clean.faa_hours_annual
WHERE public_use_hours IS NULL
UNION ALL
SELECT
    'derived engine cells disagree with total' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'PISTON + TURBINE + UNKNOWN must equal the category total' AS detail
FROM (
    SELECT
        h.year,
        h.use_category,
        SUM(h.hours) AS hours
    FROM clean.faa_hours AS h
    GROUP BY h.year, h.use_category
) AS s
INNER JOIN raw.faa_hours_by_use AS r
    ON
        s.year = r.year
        AND s.use_category = r.use_category
        AND r.engine_type = 'total'
WHERE ABS(s.hours - r.hours) > 1
UNION ALL
-- fatal event flag vs people killed on board (ground-only fatalities explain some gaps)
SELECT
    'fatal flag without on-board or ground fatality' AS check_name,
    COUNT(*) AS n_bad,
    10 AS max_allowed,
    'is_fatal but no fatality recorded in injury tables' AS detail
FROM clean.heli_accident
WHERE is_fatal AND fatalities_onboard = 0 AND COALESCE(ground_fatalities, 0) = 0
UNION ALL
SELECT
    'on-board fatality but event not fatal' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'fatalities_onboard > 0 and is_fatal = FALSE' AS detail
FROM clean.heli_accident
WHERE NOT is_fatal AND fatalities_onboard > 0
UNION ALL
SELECT
    'two-helicopter events in scope (plausible <= 10)' AS check_name,
    COUNT(DISTINCT ev_id) AS n_bad,
    10 AS max_allowed,
    COUNT(DISTINCT ev_id) || ' events with 2 helicopters in scope' AS detail
FROM clean.heli_accident
WHERE n_helicopters_in_event > 1
UNION ALL
SELECT
    '2024 investigations without findings %' AS check_name,
    100.0 * COUNT(*) FILTER (WHERE NOT has_findings) / COUNT(*) AS n_bad,
    10 AS max_allowed,
    'end-year justification: 2024 must be substantially complete' AS detail
FROM clean.heli_accident
WHERE ev_year = 2024;
