-- Dimensions. Keys are short readable codes (e.g. 'AIR_MED'), not integers: the data is
-- small, and readable keys make SQL, DAX and the Excel calculator easier to check.

-- dim_year: every year 2005-2026, with the flags that decide what a year may be used for
DROP TABLE IF EXISTS mart.dim_year CASCADE;
CREATE TABLE mart.dim_year AS
WITH
years AS (
    SELECT y::INTEGER AS year
    FROM GENERATE_SERIES(2005, 2026) AS g (y)
),

survey AS (
    SELECT DISTINCT year FROM clean.faa_hours
)

SELECT
    y.year,
    s.year IS NOT NULL AS has_faa_use_split,
    y.year BETWEEN 2008 AND 2024 AS in_study_period,
    -- mission-level rates need the FAA use split, which 2011 lacks (decision D-003)
    y.year BETWEEN 2008 AND 2024 AND s.year IS NOT NULL AS in_mission_rate_years,
    y.year >= 2025 AS is_preliminary,
    y.year < 2008 AS is_replication_only,
    CASE
        WHEN y.year BETWEEN 2005 AND 2007 THEN '2005-2007'
        WHEN y.year BETWEEN 2008 AND 2012 THEN '2008-2012'
        WHEN y.year BETWEEN 2013 AND 2017 THEN '2013-2017'
        WHEN y.year BETWEEN 2018 AND 2022 THEN '2018-2022'
        WHEN y.year BETWEEN 2023 AND 2024 THEN '2023-2024'
        ELSE '2025+ preliminary'
    END AS window_5yr,
    y.year >= 2017 AS is_post_ushst_2016,
    y.year - 2016 AS year_centred_2016
FROM years AS y
LEFT JOIN survey AS s ON y.year = s.year;
ALTER TABLE mart.dim_year ADD PRIMARY KEY (year);
COMMENT ON TABLE mart.dim_year IS 'Calendar years 2005-2026 with usage flags.';

-- dim_mission: one row per mission segment, with the FAA categories behind its hours
DROP TABLE IF EXISTS mart.dim_mission CASCADE;
CREATE TABLE mart.dim_mission AS
SELECT
    mission_segment AS mission_key,
    INITCAP(REPLACE(mission_segment, '_', ' ')) AS mission_name,
    STRING_AGG(use_category, ' + ' ORDER BY use_category) AS faa_use_categories,
    RANK() OVER (ORDER BY mission_segment) AS sort_order
FROM clean.ref_mission_faa_category
GROUP BY mission_segment;
ALTER TABLE mart.dim_mission ADD PRIMARY KEY (mission_key);
COMMENT ON TABLE mart.dim_mission IS
'Mission segments (reference/mission_crosswalk.csv) and the FAA use categories in their hours.';

-- dim_engine_type
DROP TABLE IF EXISTS mart.dim_engine_type CASCADE;
CREATE TABLE mart.dim_engine_type (
    engine_type_key TEXT PRIMARY KEY,
    engine_type_name TEXT NOT NULL,
    note TEXT
);
INSERT INTO mart.dim_engine_type VALUES
('PISTON', 'Piston', 'NTSB REC; FAA Rotorcraft Piston'),
('TURBINE', 'Turbine', 'NTSB turboshaft/turboprop; FAA Rotorcraft Turbine (all)'),
(
    'UNKNOWN', 'Unknown / not split',
    'Accidents: engine type not recorded. Hours: FAA suppressed both engine cells.'
);
COMMENT ON TABLE mart.dim_engine_type IS 'Engine type (shared by both fact tables).';

-- dim_phase: phase groups (the grain used in analysis) with their member codes
DROP TABLE IF EXISTS mart.dim_phase CASCADE;
CREATE TABLE mart.dim_phase AS
SELECT
    phase_group AS phase_key,
    INITCAP(REPLACE(phase_group, '_', ' ')) AS phase_name,
    STRING_AGG(phase_code || ' ' || phase_name, '; ' ORDER BY phase_code) AS member_codes
FROM clean.ref_phase
GROUP BY phase_group;
ALTER TABLE mart.dim_phase ADD PRIMARY KEY (phase_key);
COMMENT ON TABLE mart.dim_phase IS 'Phase-of-flight groups (reference/phase_groups.csv).';

-- dim_defining_event: defining-event groups with their member codes
DROP TABLE IF EXISTS mart.dim_defining_event CASCADE;
CREATE TABLE mart.dim_defining_event AS
SELECT
    event_group AS defining_event_key,
    INITCAP(REPLACE(event_group, '_', ' ')) AS defining_event_name,
    STRING_AGG(occurrence_code || ' ' || occurrence_name, '; ' ORDER BY occurrence_code)
        AS member_codes
FROM clean.ref_occurrence
GROUP BY event_group;
ALTER TABLE mart.dim_defining_event ADD PRIMARY KEY (defining_event_key);
COMMENT ON TABLE mart.dim_defining_event IS
'Defining-event groups (reference/occurrence_groups.csv).';

-- dim_condition: every light x weather combination (4 x 3 = 12 rows)
DROP TABLE IF EXISTS mart.dim_condition CASCADE;
CREATE TABLE mart.dim_condition AS
SELECT
    l.light_group || '|' || w.weather AS condition_key,
    l.light_group,
    w.weather,
    l.sort_order * 10 + w.sort_order AS sort_order
FROM (
    VALUES ('DAY', 1), ('TWILIGHT', 2), ('NIGHT', 3), ('UNKNOWN', 4)
) AS l (light_group, sort_order)
CROSS JOIN (
    VALUES ('VMC', 1), ('IMC', 2), ('UNKNOWN', 3)
) AS w (weather, sort_order);
ALTER TABLE mart.dim_condition ADD PRIMARY KEY (condition_key);
COMMENT ON TABLE mart.dim_condition IS 'Light condition x basic weather (VMC/IMC).';
