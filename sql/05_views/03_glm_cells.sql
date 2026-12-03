-- Cells for the Phase 3 rate model (Poisson / negative-binomial GLM).
-- Grain: year x mission x engine type, with accidents and FAA hours (the offset).
-- Rules (decision D-009):
--   * only years with the FAA use split (2008-2024 except 2011);
--   * only PISTON and TURBINE: an accident with unknown engine type has no matching
--     hours cell, and FAA "unsplit" hours have no matching accidents;
--   * a mission-year where FAA hid both engine cells of one of its use categories is
--     left out completely (accidents and hours): its piston and turbine hours are
--     incomplete, so a rate on them would be too high (D-007, affects 3 missions in 2024);
--   * cells with zero hours are left out (log(0) offset is undefined; no accident falls
--     in such a cell - see the funnel in docs/frequency_results.md).
DROP VIEW IF EXISTS mart.v_glm_cells CASCADE;
CREATE VIEW mart.v_glm_cells AS
WITH
unsplit_mission_years AS (
    SELECT DISTINCT
        year,
        mission_key
    FROM mart.fact_exposure
    WHERE engine_type_key = 'UNKNOWN' AND hours > 0
),

exposure AS (
    SELECT
        x.year,
        y.year_centred_2016,
        x.mission_key,
        x.engine_type_key,
        x.hours,
        x.var_hours
    FROM mart.fact_exposure AS x
    INNER JOIN mart.dim_year AS y ON x.year = y.year
    WHERE
        y.in_mission_rate_years
        AND x.engine_type_key IN ('PISTON', 'TURBINE')
        AND x.hours > 0
        -- anti-join: drop mission-years with an unsplit hours cell
        AND NOT EXISTS (
            SELECT 1
            FROM unsplit_mission_years AS u
            WHERE x.year = u.year AND x.mission_key = u.mission_key
        )
),

accidents AS (
    SELECT
        year,
        mission_key,
        engine_type_key,
        COUNT(*) AS accidents,
        COUNT(*) FILTER (WHERE is_fatal) AS fatal_accidents
    FROM mart.fact_accident
    WHERE in_rate_scope
    GROUP BY year, mission_key, engine_type_key
)

SELECT
    e.year,
    e.year_centred_2016,
    e.mission_key,
    e.engine_type_key,
    e.hours,
    e.var_hours,
    COALESCE(a.accidents, 0) AS accidents,
    COALESCE(a.fatal_accidents, 0) AS fatal_accidents
FROM exposure AS e
-- multi-key join: a cell is identified by all three keys together
LEFT JOIN accidents AS a
    ON
        e.year = a.year
        AND e.mission_key = a.mission_key
        AND e.engine_type_key = a.engine_type_key;
COMMENT ON VIEW mart.v_glm_cells IS
'Year x mission x engine cells (accidents, hours) for the rate GLM; rules in decision D-009.';
