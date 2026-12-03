-- Typed versions of the hand-reviewed reference files (raw.ref_* are exact CSV copies).

-- 1. Mission crosswalk rules: first matching rule (lowest rule_order) wins.
DROP TABLE IF EXISTS clean.ref_mission_rule CASCADE;
CREATE TABLE clean.ref_mission_rule AS
SELECT
    rule_order::INTEGER AS rule_order,
    far_part,
    type_fly,
    air_medical,
    site_seeing,
    mission_segment,
    faa_use_categories,
    rationale
FROM raw.ref_mission_crosswalk;
ALTER TABLE clean.ref_mission_rule ADD PRIMARY KEY (rule_order);
COMMENT ON TABLE clean.ref_mission_rule IS
'Mission crosswalk rules from reference/mission_crosswalk.csv; ''*'' matches any value.';

-- 2. FAA use categories that make up each mission segment's denominator (one row each).
DROP TABLE IF EXISTS clean.ref_mission_faa_category CASCADE;
CREATE TABLE clean.ref_mission_faa_category AS
SELECT DISTINCT
    r.mission_segment,
    c.use_category
FROM clean.ref_mission_rule AS r
CROSS JOIN LATERAL UNNEST(STRING_TO_ARRAY(r.faa_use_categories, '|')) AS c (use_category);
ALTER TABLE clean.ref_mission_faa_category ADD PRIMARY KEY (use_category);
COMMENT ON TABLE clean.ref_mission_faa_category IS
'FAA use category -> mission segment. Primary key on use_category proves no FAA hour is '
'counted in two segments.';

-- 3. Phase of flight codes (first 3 digits of the Events_Sequence occurrence code).
DROP TABLE IF EXISTS clean.ref_phase CASCADE;
CREATE TABLE clean.ref_phase AS
SELECT
    phase_code,
    phase_name,
    phase_group,
    source AS code_source,
    rationale
FROM raw.ref_phase_groups;
ALTER TABLE clean.ref_phase ADD PRIMARY KEY (phase_code);
COMMENT ON TABLE clean.ref_phase IS
'NTSB phase-of-flight codes with an analysis group (reference/phase_groups.csv).';

-- 4. Occurrence (event type) codes (last 3 digits of the occurrence code).
DROP TABLE IF EXISTS clean.ref_occurrence CASCADE;
CREATE TABLE clean.ref_occurrence AS
SELECT
    occurrence_code,
    occurrence_name,
    event_group,
    source AS code_source,
    rationale
FROM raw.ref_occurrence_groups;
ALTER TABLE clean.ref_occurrence ADD PRIMARY KEY (occurrence_code);
COMMENT ON TABLE clean.ref_occurrence IS
'NTSB occurrence codes with a defining-event group (reference/occurrence_groups.csv).';

-- 5. FAA's 2011 rotorcraft-hours estimate (Aerospace Forecast; no 2011 survey, D-003).
-- Used only for the all-mission trend (Q4), always flagged, never for mission rates.
DROP TABLE IF EXISTS clean.ref_faa_hours_2011_forecast CASCADE;
CREATE TABLE clean.ref_faa_hours_2011_forecast AS
SELECT
    year::INTEGER AS year,
    engine_type,
    hours_thousands::NUMERIC * 1000 AS hours,
    source,
    location,
    note
FROM raw.ref_faa_hours_2011_forecast;
ALTER TABLE clean.ref_faa_hours_2011_forecast ADD PRIMARY KEY (year, engine_type);
COMMENT ON TABLE clean.ref_faa_hours_2011_forecast IS
'2011 rotorcraft hours from FAA Aerospace Forecast FY2013-2033 Table 29 (estimate, no SE).';
