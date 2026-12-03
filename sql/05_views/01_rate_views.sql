-- Views read by Power BI, Excel and the notebooks. Business logic lives here, not in the
-- .pbix. Rule (sample-size gate): no single-year rate for a single mission is published,
-- only pooled windows and rolling 5-year rates.

-- 1. Mission x year: counts and hours, plus a rolling 5-year rate (window function).
DROP VIEW IF EXISTS mart.v_rates_by_mission_year CASCADE;
CREATE VIEW mart.v_rates_by_mission_year AS
WITH
grid AS (
    -- every mission x study year, so years with zero accidents still appear
    SELECT
        y.year,
        y.in_mission_rate_years,
        m.mission_key
    FROM mart.dim_year AS y
    CROSS JOIN mart.dim_mission AS m
    WHERE y.in_study_period
),

acc AS (
    SELECT
        year,
        mission_key,
        COUNT(*) AS accidents,
        COUNT(*) FILTER (WHERE is_fatal) AS fatal_accidents
    FROM mart.fact_accident
    WHERE in_rate_scope
    GROUP BY year, mission_key
),

expo AS (
    SELECT
        year,
        mission_key,
        SUM(hours) AS hours,
        SUM(var_hours) AS var_hours
    FROM mart.fact_exposure
    GROUP BY year, mission_key
),

joined AS (
    SELECT
        g.year,
        g.mission_key,
        g.in_mission_rate_years,
        COALESCE(a.accidents, 0) AS accidents,
        COALESCE(a.fatal_accidents, 0) AS fatal_accidents,
        e.hours,
        e.var_hours,
        -- a year without FAA use-split hours (2011) contributes to neither side of a rate
        CASE WHEN g.in_mission_rate_years THEN COALESCE(a.accidents, 0) END AS rate_accidents,
        CASE WHEN g.in_mission_rate_years THEN COALESCE(a.fatal_accidents, 0) END AS rate_fatal
    FROM grid AS g
    LEFT JOIN acc AS a ON g.year = a.year AND g.mission_key = a.mission_key
    LEFT JOIN expo AS e ON g.year = e.year AND g.mission_key = e.mission_key
),

rolling AS (
    SELECT
        j.*,
        SUM(j.rate_accidents) OVER w5 AS accidents_5yr,
        SUM(j.rate_fatal) OVER w5 AS fatal_5yr,
        SUM(j.hours) OVER w5 AS hours_5yr,
        SUM(j.var_hours) OVER w5 AS var_hours_5yr,
        COUNT(j.hours) OVER w5 AS years_with_hours_5yr
    FROM joined AS j
    WINDOW w5 AS (
        PARTITION BY j.mission_key ORDER BY j.year
        ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
    )
)

SELECT
    year,
    mission_key,
    accidents,
    fatal_accidents,
    hours,
    var_hours,
    SQRT(var_hours) AS se_hours,
    accidents_5yr,
    fatal_5yr,
    hours_5yr,
    SQRT(var_hours_5yr) AS se_hours_5yr,
    years_with_hours_5yr,
    -- rolling rates only once the window holds at least 4 surveyed years
    CASE
        WHEN years_with_hours_5yr >= 4 THEN 1e5 * accidents_5yr / hours_5yr
    END AS accident_rate_5yr_per_100k,
    CASE
        WHEN years_with_hours_5yr >= 4 THEN 1e5 * fatal_5yr / hours_5yr
    END AS fatal_rate_5yr_per_100k
FROM rolling;
COMMENT ON VIEW mart.v_rates_by_mission_year IS
'Mission x year counts/hours and trailing 5-year rates (no single-year mission rates).';

-- 2. Mission x fixed window (and the full period): pooled rates.
DROP VIEW IF EXISTS mart.v_rates_by_mission_window CASCADE;
CREATE VIEW mart.v_rates_by_mission_window AS
WITH
by_window AS (
    SELECT
        y.window_5yr AS period,
        r.mission_key,
        SUM(r.rate_accidents) AS accidents,
        SUM(r.rate_fatal) AS fatal_accidents,
        SUM(r.hours) AS hours,
        SQRT(SUM(r.var_hours)) AS se_hours
    FROM (
        SELECT
            year,
            mission_key,
            hours,
            var_hours,
            CASE WHEN hours IS NOT NULL THEN accidents END AS rate_accidents,
            CASE WHEN hours IS NOT NULL THEN fatal_accidents END AS rate_fatal
        FROM mart.v_rates_by_mission_year
    ) AS r
    INNER JOIN mart.dim_year AS y ON r.year = y.year
    GROUP BY GROUPING SETS ((y.window_5yr, r.mission_key), (r.mission_key))
)

SELECT
    COALESCE(period, '2008-2024 (excl. 2011)') AS period,
    mission_key,
    accidents,
    fatal_accidents,
    hours,
    se_hours,
    1e5 * accidents / hours AS accident_rate_per_100k,
    1e5 * fatal_accidents / hours AS fatal_rate_per_100k
FROM by_window;
COMMENT ON VIEW mart.v_rates_by_mission_window IS
'Pooled mission rates per fixed 5-year window and for the full period (2011 excluded).';

-- 3. All-mission rates by year, both denominators (D-002), with year-on-year change.
DROP VIEW IF EXISTS mart.v_rates_annual CASCADE;
CREATE VIEW mart.v_rates_annual AS
WITH
acc AS (
    SELECT
        year,
        COUNT(*) AS accidents_all,
        COUNT(*) FILTER (WHERE is_fatal) AS fatal_all,
        COUNT(*) FILTER (WHERE in_rate_scope) AS accidents,
        COUNT(*) FILTER (WHERE in_rate_scope AND is_fatal) AS fatal_accidents
    FROM mart.fact_accident
    GROUP BY year
)

SELECT
    e.year,
    a.accidents_all AS accidents_incl_experimental,
    a.fatal_all AS fatal_incl_experimental,
    a.accidents,
    a.fatal_accidents,
    e.rotorcraft_hours,
    e.civil_hours_excl_public_use,
    e.public_use_pct,
    1e5 * a.accidents / e.rotorcraft_hours AS accident_rate_per_100k,
    1e5 * a.fatal_accidents / e.rotorcraft_hours AS fatal_rate_per_100k,
    1e5 * a.accidents / e.civil_hours_excl_public_use AS accident_rate_excl_public_use,
    1e5 * a.fatal_accidents / e.civil_hours_excl_public_use AS fatal_rate_excl_public_use,
    a.accidents - LAG(a.accidents) OVER (ORDER BY e.year) AS accidents_change_vs_prior_year,
    e.is_survey_year,
    e.hours_note
FROM mart.fact_exposure_annual AS e
INNER JOIN acc AS a ON e.year = a.year;
COMMENT ON VIEW mart.v_rates_annual IS
'All-mission accidents and rates by year 2008-2024, with and without public-use hours.';

-- 4. Severity by mission (no hours needed; experimental helicopters included).
DROP VIEW IF EXISTS mart.v_severity CASCADE;
CREATE VIEW mart.v_severity AS
WITH
sev AS (
    SELECT
        mission_key,
        COUNT(*) AS accidents,
        COUNT(*) FILTER (WHERE is_fatal) AS fatal_accidents,
        COUNT(*) FILTER (WHERE is_destroyed) AS destroyed,
        SUM(fatalities_onboard) AS fatalities_onboard
    FROM mart.fact_accident
    GROUP BY mission_key
),

freq AS (
    SELECT
        mission_key,
        accident_rate_per_100k
    FROM mart.v_rates_by_mission_window
    WHERE period = '2008-2024 (excl. 2011)'
)

SELECT
    s.mission_key,
    s.accidents,
    s.fatal_accidents,
    s.destroyed,
    s.fatalities_onboard,
    ROUND(100.0 * s.fatal_accidents / s.accidents, 1) AS pct_fatal,
    f.accident_rate_per_100k,
    RANK() OVER (ORDER BY 1.0 * s.fatal_accidents / s.accidents DESC) AS severity_rank,
    RANK() OVER (ORDER BY f.accident_rate_per_100k DESC) AS frequency_rank
FROM sev AS s
LEFT JOIN freq AS f ON s.mission_key = f.mission_key;
COMMENT ON VIEW mart.v_severity IS
'P(fatal | accident) by mission 2008-2024 (incl. experimental) with severity and frequency ranks.';

-- 5. Accident detail for the Power BI drill-down page.
DROP VIEW IF EXISTS mart.v_accident_detail CASCADE;
CREATE VIEW mart.v_accident_detail AS
SELECT
    f.ev_id,
    f.aircraft_key,
    f.ntsb_no,
    f.ev_date,
    f.year,
    f.mission_key,
    f.engine_type_key,
    f.phase_key,
    f.defining_event_key,
    f.condition_key,
    f.is_fatal,
    f.fatalities_onboard,
    f.acft_make,
    f.acft_model,
    LEFT(n.probable_cause, 400) AS probable_cause_excerpt
FROM mart.fact_accident AS f
LEFT JOIN clean.heli_narrative AS n
    ON f.ev_id = n.ev_id AND f.aircraft_key = n.aircraft_key;
COMMENT ON VIEW mart.v_accident_detail IS
'One row per helicopter accident with a 400-character NTSB probable-cause excerpt.';
