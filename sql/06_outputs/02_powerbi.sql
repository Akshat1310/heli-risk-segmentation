-- Phase 5: the views Power BI imports (powerbi/model_spec.md lists them all).
-- Rule: no business logic in the .pbix. Scope filters, flags and published reference
-- figures are decided here; DAX only adds up rows and divides.

-- 1. Year dimension for the report: the 2008-2024 study period only.
DROP VIEW IF EXISTS mart.v_pbi_dim_year CASCADE;
CREATE VIEW mart.v_pbi_dim_year AS
SELECT
    year,
    window_5yr,
    in_mission_rate_years,
    is_post_ushst_2016,
    CAST(year AS text) AS year_label
FROM mart.dim_year
WHERE in_study_period;
COMMENT ON VIEW mart.v_pbi_dim_year IS
'Power BI year dimension: 2008-2024; in_mission_rate_years is FALSE for 2011 (no FAA split).';

-- 2. Accident fact (grain: helicopter x event), the same rate scope as every rate.
DROP VIEW IF EXISTS mart.v_pbi_fact_accident CASCADE;
CREATE VIEW mart.v_pbi_fact_accident AS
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
    f.is_serious,
    COALESCE(f.is_destroyed, FALSE) AS is_destroyed,
    f.fatalities_onboard,
    f.serious_injuries_onboard,
    -- TRUE when the accident belongs in a mission rate numerator (2011 has no hours)
    y.in_mission_rate_years AS counts_in_mission_rate,
    f.acft_make,
    f.acft_model,
    LEFT(n.probable_cause, 400) AS probable_cause_excerpt
FROM mart.fact_accident AS f
INNER JOIN mart.dim_year AS y ON f.year = y.year
LEFT JOIN clean.heli_narrative AS n
    ON f.ev_id = n.ev_id AND f.aircraft_key = n.aircraft_key
WHERE
    f.in_rate_scope
    AND y.in_study_period;
COMMENT ON VIEW mart.v_pbi_fact_accident IS
'Power BI accident fact: rate-scope helicopter accidents 2008-2024 with keys, flags, excerpt.';

-- 3. Exposure fact (grain: year x mission x engine type), mission-rate years only.
DROP VIEW IF EXISTS mart.v_pbi_fact_exposure CASCADE;
CREATE VIEW mart.v_pbi_fact_exposure AS
SELECT
    e.year,
    e.mission_key,
    e.engine_type_key,
    e.hours,
    e.var_hours,
    e.includes_derived_cells
FROM mart.fact_exposure AS e
INNER JOIN mart.dim_year AS y ON e.year = y.year
WHERE y.in_mission_rate_years;
COMMENT ON VIEW mart.v_pbi_fact_exposure IS
'Power BI exposure fact: FAA survey hours by year x mission x engine, 2008-2024 excl. 2011.';

-- 4. Validation card: our annual counts and rates next to USHST published figures.
-- USHST definition = all U.S. civil helicopters, so experimental ones are included here.
DROP VIEW IF EXISTS mart.v_validation_ushst CASCADE;
CREATE VIEW mart.v_validation_ushst AS
WITH
published AS (
    -- USHST preliminary annual figures (sources in docs/validation.md)
    SELECT
        v.year,
        v.ushst_accidents,
        v.ushst_accident_rate
    FROM (VALUES (2017, 123, 3.55), (2018, 121, 3.62))
        AS v (year, ushst_accidents, ushst_accident_rate)
)

SELECT
    p.year,
    p.ushst_accidents,
    r.accidents_incl_experimental AS our_accidents,
    ROUND(
        100.0 * (r.accidents_incl_experimental - p.ushst_accidents) / p.ushst_accidents, 1
    ) AS accidents_gap_pct,
    p.ushst_accident_rate,
    1e5 * r.accidents_incl_experimental / r.rotorcraft_hours AS our_accident_rate,
    r.rotorcraft_hours AS faa_survey_hours,
    -- hours USHST must have used, given its own count and rate
    1e5 * p.ushst_accidents / p.ushst_accident_rate AS hours_implied_by_ushst
FROM published AS p
INNER JOIN mart.v_rates_annual AS r ON p.year = r.year;
COMMENT ON VIEW mart.v_validation_ushst IS
'Validation card: our helicopter accident counts/rates vs USHST published 2017 and 2018.';
