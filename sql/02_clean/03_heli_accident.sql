-- Study table: 2008-2024 (2024 = last year with FAA flight hours; 94% of 2024
-- investigations have findings - see docs/data_quality_report.md).
DROP TABLE IF EXISTS clean.heli_accident CASCADE;
CREATE TABLE clean.heli_accident AS
-- the table is a filtered copy of the view, so SELECT * is intended
SELECT *  -- noqa: AM04
FROM clean.v_heli_scope
WHERE ev_year BETWEEN 2008 AND 2024;

ALTER TABLE clean.heli_accident ADD PRIMARY KEY (ev_id, aircraft_key);
CREATE INDEX ON clean.heli_accident (ev_year, mission_segment);

COMMENT ON TABLE clean.heli_accident IS
'U.S. civil helicopter accidents 2008-2024, one row per helicopter per event. '
'Used for all rates (in_rate_scope only) and models.';
COMMENT ON COLUMN clean.heli_accident.ev_id IS
'NTSB event id (one event can involve 2 helicopters).';
COMMENT ON COLUMN clean.heli_accident.aircraft_key IS 'Aircraft number within the event (1, 2).';
COMMENT ON COLUMN clean.heli_accident.ntsb_no IS 'NTSB case number, e.g. ERA22LA123.';
COMMENT ON COLUMN clean.heli_accident.is_territory_or_offshore IS
'TRUE when ev_state is not one of the 50 states + DC (Puerto Rico, Gulf of Mexico, ...).';
COMMENT ON COLUMN clean.heli_accident.mission_segment IS
'Mission segment from reference/mission_crosswalk.csv (first matching rule).';
COMMENT ON COLUMN clean.heli_accident.crosswalk_rule IS 'rule_order of the crosswalk rule used.';
COMMENT ON COLUMN clean.heli_accident.is_experimental IS
'Amateur-built (NTSB homebuilt = Y). Hours are in FAA Experimental, not Rotorcraft.';
COMMENT ON COLUMN clean.heli_accident.in_rate_scope IS
'TRUE = counted in rates (not experimental; decision D-001).';
COMMENT ON COLUMN clean.heli_accident.engine_type IS
'PISTON (reciprocating) / TURBINE (turboshaft etc.) / UNKNOWN.';
COMMENT ON COLUMN clean.heli_accident.engine_type_source IS
'engines table, or make/model lookup when the engine record is missing (decision D-005).';
COMMENT ON COLUMN clean.heli_accident.is_fatal IS
'Event highest injury = fatal (USHST convention).';
COMMENT ON COLUMN clean.heli_accident.is_serious IS 'Event highest injury = serious (not fatal).';
COMMENT ON COLUMN clean.heli_accident.is_destroyed IS 'Aircraft damage = destroyed.';
COMMENT ON COLUMN clean.heli_accident.fatalities_onboard IS
'People on board this helicopter who died (injury table).';
COMMENT ON COLUMN clean.heli_accident.post_crash_fire IS
'Fire after impact (acft_fire GRD or BOTH); NULL when NTSB recorded unknown.';
COMMENT ON COLUMN clean.heli_accident.light_group IS
'DAY / TWILIGHT (dawn, dusk) / NIGHT / UNKNOWN.';
COMMENT ON COLUMN clean.heli_accident.weather IS 'Basic weather: VMC / IMC / UNKNOWN.';
COMMENT ON COLUMN clean.heli_accident.phase_code IS 'Phase of flight of the defining event.';
COMMENT ON COLUMN clean.heli_accident.phase_group IS 'Phase group (reference/phase_groups.csv).';
COMMENT ON COLUMN clean.heli_accident.defining_event_code IS
'Occurrence code of the defining event (Events_Sequence, defining_ev = TRUE).';
COMMENT ON COLUMN clean.heli_accident.defining_event_group IS
'Defining-event group (reference/occurrence_groups.csv).';
COMMENT ON COLUMN clean.heli_accident.pic_category IS
'Crew category of the pilot in command (crew no. 1): PLT, FLTI, DSTU, KPLT, CPLT.';
COMMENT ON COLUMN clean.heli_accident.pic_total_hours IS
'PIC total flight hours, all aircraft (NULL if missing or a placeholder > 60,000).';
COMMENT ON COLUMN clean.heli_accident.pic_make_model_hours IS
'PIC hours in this make and model (time in type).';
COMMENT ON COLUMN clean.heli_accident.has_findings IS
'NTSB has recorded findings (investigation substantially complete).';
COMMENT ON COLUMN clean.heli_accident.n_helicopters_in_event IS
'Helicopters in scope in the same event (2 = e.g. a mid-air between two helicopters).';
