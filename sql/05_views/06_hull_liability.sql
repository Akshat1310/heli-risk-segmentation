-- Phase 4b: hull and liability measures by mission (D-017).
-- An insurer sells hull cover (damage to the helicopter) and liability cover (people
-- hurt) separately. NTSB has no claim costs, so two proxies are used:
--   hull    = helicopters destroyed (one per accident at most -> a Poisson count),
--   people  = fatalities onboard, and fatalities + serious injuries onboard
--             (several per accident -> NOT a Poisson count; Python handles that).
-- Scope = the Phase 3 rate scope: experimental helicopters excluded, 2008-2024, years with
-- the FAA use split only (2011 excluded), hours from mart.v_rates_by_mission_window.

-- 1. Accident grain: the per-accident people counts the bootstrap resamples.
DROP VIEW IF EXISTS mart.v_hull_liability_accidents CASCADE;
CREATE VIEW mart.v_hull_liability_accidents AS
SELECT
    f.ev_id,
    f.aircraft_key,
    f.year,
    f.mission_key,
    -- an unknown damage level is not counted as destroyed (count reported separately)
    COALESCE(f.is_destroyed, FALSE) AS is_destroyed,
    f.is_destroyed IS NULL AS damage_unknown,
    f.fatalities_onboard,
    f.serious_injuries_onboard,
    f.fatalities_onboard + f.serious_injuries_onboard AS fatal_or_serious_onboard
FROM mart.fact_accident AS f
INNER JOIN mart.dim_year AS y ON f.year = y.year
WHERE
    f.in_rate_scope
    AND y.in_mission_rate_years;
COMMENT ON VIEW mart.v_hull_liability_accidents IS
'Rate-scope helicopter accidents (2008-2024 excl. 2011): destroyed flag and people onboard.';

-- 2. Mission grain: counts and the full-period hours of the Phase 3 rates.
DROP VIEW IF EXISTS mart.v_hull_liability_by_mission CASCADE;
CREATE VIEW mart.v_hull_liability_by_mission AS
WITH
counts AS (
    SELECT
        mission_key,
        COUNT(*) AS accidents,
        COUNT(*) FILTER (WHERE is_destroyed) AS destroyed,
        COUNT(*) FILTER (WHERE damage_unknown) AS damage_unknown,
        COUNT(*) FILTER (WHERE fatalities_onboard > 0) AS accidents_with_fatality,
        SUM(fatalities_onboard) AS fatalities,
        SUM(serious_injuries_onboard) AS serious_injuries,
        SUM(fatal_or_serious_onboard) AS fatal_or_serious,
        MAX(fatal_or_serious_onboard) AS max_fatal_or_serious_per_accident
    FROM mart.v_hull_liability_accidents
    GROUP BY mission_key
),

expo AS (
    SELECT
        mission_key,
        accidents AS rate_view_accidents,
        hours,
        se_hours
    FROM mart.v_rates_by_mission_window
    WHERE period = '2008-2024 (excl. 2011)'
)

SELECT
    h.mission_key,
    COALESCE(c.accidents, 0) AS accidents,
    h.rate_view_accidents,
    COALESCE(c.destroyed, 0) AS destroyed,
    COALESCE(c.damage_unknown, 0) AS damage_unknown,
    COALESCE(c.accidents_with_fatality, 0) AS accidents_with_fatality,
    COALESCE(c.fatalities, 0) AS fatalities,
    COALESCE(c.serious_injuries, 0) AS serious_injuries,
    COALESCE(c.fatal_or_serious, 0) AS fatal_or_serious,
    c.max_fatal_or_serious_per_accident,
    h.hours,
    h.se_hours,
    1e5 * COALESCE(c.destroyed, 0) / h.hours AS hull_loss_rate_per_100k,
    1e5 * COALESCE(c.fatalities, 0) / h.hours AS fatalities_per_100k,
    1e5 * COALESCE(c.fatal_or_serious, 0) / h.hours AS fatal_or_serious_per_100k
FROM expo AS h
LEFT JOIN counts AS c ON h.mission_key = c.mission_key;
COMMENT ON VIEW mart.v_hull_liability_by_mission IS
'Hull-loss and people (fatal, fatal + serious) counts and rates per 100k hours by mission.';
