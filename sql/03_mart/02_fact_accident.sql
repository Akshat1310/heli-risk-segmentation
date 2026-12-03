-- fact_accident: grain = one helicopter in one accident, 2008-2024.
DROP TABLE IF EXISTS mart.fact_accident CASCADE;
CREATE TABLE mart.fact_accident AS
SELECT
    a.ev_id,
    a.aircraft_key,
    a.ntsb_no,
    a.ev_date,
    -- conformed keys (shared with fact_exposure)
    a.ev_year AS year,
    a.mission_segment AS mission_key,
    a.engine_type AS engine_type_key,
    -- keys to accident-only dimensions
    a.phase_group AS phase_key,
    a.defining_event_group AS defining_event_key,
    a.light_group || '|' || a.weather AS condition_key,
    -- flags and measures
    a.in_rate_scope,
    a.is_experimental,
    a.is_fatal,
    a.is_serious,
    a.is_destroyed,
    a.fatalities_onboard,
    a.serious_injuries_onboard,
    a.post_crash_fire,
    a.pic_category,
    a.pic_total_hours,
    a.pic_make_model_hours,
    a.far_part,
    a.acft_make,
    a.acft_model,
    a.is_territory_or_offshore,
    a.n_helicopters_in_event,
    a.has_findings
FROM clean.heli_accident AS a;

ALTER TABLE mart.fact_accident ADD PRIMARY KEY (ev_id, aircraft_key);
ALTER TABLE mart.fact_accident
ADD FOREIGN KEY (year) REFERENCES mart.dim_year (year),
ADD FOREIGN KEY (mission_key) REFERENCES mart.dim_mission (mission_key),
ADD FOREIGN KEY (engine_type_key) REFERENCES mart.dim_engine_type (engine_type_key),
ADD FOREIGN KEY (phase_key) REFERENCES mart.dim_phase (phase_key),
ADD FOREIGN KEY (defining_event_key) REFERENCES mart.dim_defining_event (defining_event_key),
ADD FOREIGN KEY (condition_key) REFERENCES mart.dim_condition (condition_key);

COMMENT ON TABLE mart.fact_accident IS
'One row per helicopter per accident, 2008-2024. Rates use only in_rate_scope = TRUE.';
COMMENT ON COLUMN mart.fact_accident.in_rate_scope IS
'TRUE = counts in rates (experimental helicopters excluded, D-001).';
