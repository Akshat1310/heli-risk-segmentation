-- Child tables, restricted to helicopters in clean.heli_accident (semi-joins via EXISTS).

-- Crew: one row per crew member, with total and time-in-type hours pivoted.
DROP TABLE IF EXISTS clean.heli_crew CASCADE;
CREATE TABLE clean.heli_crew AS
WITH hours AS (
    SELECT
        ev_id,
        aircraft_key,
        crew_no,
        MAX(flight_hours) FILTER (
            WHERE TRIM(flight_type) = 'TOTL' AND TRIM(flight_craft) = 'ALL'
        ) AS total_hours,
        MAX(flight_hours) FILTER (
            WHERE TRIM(flight_type) = 'TOTL' AND TRIM(flight_craft) = 'MAKE'
        ) AS make_model_hours,
        MAX(flight_hours) FILTER (
            WHERE TRIM(flight_type) = 'TOTL' AND TRIM(flight_craft) = 'NGHT'
        ) AS night_hours,
        MAX(flight_hours) FILTER (
            WHERE TRIM(flight_type) = 'L90D' AND TRIM(flight_craft) = 'ALL'
        ) AS last_90_days_hours
    FROM raw.avall_flight_time
    GROUP BY ev_id, aircraft_key, crew_no
)

SELECT
    c.ev_id,
    c.aircraft_key,
    c.crew_no,
    TRIM(c.crew_category) AS crew_category,
    c.crew_age,
    TRIM(c.crew_inj_level) AS injury_level,
    c.crew_no = 1 AND TRIM(c.crew_category) IN ('PLT', 'FLTI', 'DSTU', 'KPLT', 'CPLT') AS is_pic,
    CASE WHEN h.total_hours BETWEEN 0 AND 60000 THEN h.total_hours END AS total_hours,
    CASE WHEN h.make_model_hours BETWEEN 0 AND 60000 THEN h.make_model_hours END
        AS make_model_hours,
    CASE WHEN h.night_hours BETWEEN 0 AND 60000 THEN h.night_hours END AS night_hours,
    CASE WHEN h.last_90_days_hours BETWEEN 0 AND 2200 THEN h.last_90_days_hours END
        AS last_90_days_hours
FROM raw.avall_flight_crew AS c
LEFT JOIN hours AS h
    ON c.ev_id = h.ev_id AND c.aircraft_key = h.aircraft_key AND c.crew_no = h.crew_no
WHERE EXISTS (
    SELECT 1 FROM clean.heli_accident AS a
    WHERE a.ev_id = c.ev_id AND a.aircraft_key = c.aircraft_key
);
ALTER TABLE clean.heli_crew ADD PRIMARY KEY (ev_id, aircraft_key, crew_no);
COMMENT ON TABLE clean.heli_crew IS
'Flight crew of helicopters in clean.heli_accident, hours pivoted (placeholders set NULL).';

-- Findings: NTSB investigation findings (cause / factor), for the cause-mix analysis.
DROP TABLE IF EXISTS clean.heli_findings CASCADE;
CREATE TABLE clean.heli_findings AS
SELECT
    f.ev_id,
    f.aircraft_key,
    f.finding_no,
    TRIM(f.finding_code) AS finding_code,
    TRIM(f.finding_description) AS finding_description,
    TRIM(f.category_no) AS category_no,
    TRIM(f.cause_factor) AS cause_factor,
    TRIM(f.cm_inpc) AS in_probable_cause
FROM raw.avall_findings AS f
WHERE EXISTS (
    SELECT 1 FROM clean.heli_accident AS a
    WHERE a.ev_id = f.ev_id AND a.aircraft_key = f.aircraft_key
);
ALTER TABLE clean.heli_findings ADD PRIMARY KEY (ev_id, aircraft_key, finding_no);
COMMENT ON TABLE clean.heli_findings IS 'NTSB findings for helicopters in clean.heli_accident.';

-- Sequence of events, decoded with the phase and occurrence reference tables.
DROP TABLE IF EXISTS clean.heli_sequence CASCADE;
CREATE TABLE clean.heli_sequence AS
SELECT
    s.ev_id,
    s.aircraft_key,
    s.occurrence_no,
    TRIM(s.phase_no) AS phase_code,
    p.phase_group,
    TRIM(s.eventsoe_no) AS occurrence_code,
    o.event_group,
    TRIM(s.occurrence_description) AS occurrence_description,
    COALESCE(s.defining_ev, FALSE) AS is_defining_event
FROM raw.avall_events_sequence AS s
LEFT JOIN clean.ref_phase AS p ON TRIM(s.phase_no) = p.phase_code
LEFT JOIN clean.ref_occurrence AS o ON TRIM(s.eventsoe_no) = o.occurrence_code
WHERE EXISTS (
    SELECT 1 FROM clean.heli_accident AS a
    WHERE a.ev_id = s.ev_id AND a.aircraft_key = s.aircraft_key
);
ALTER TABLE clean.heli_sequence ADD PRIMARY KEY (ev_id, aircraft_key, occurrence_no);
COMMENT ON TABLE clean.heli_sequence IS
'Sequence of events for helicopters in clean.heli_accident, decoded.';

-- Narratives: NTSB probable-cause statement (for drill-down excerpts in Power BI).
DROP TABLE IF EXISTS clean.heli_narrative CASCADE;
CREATE TABLE clean.heli_narrative AS
SELECT
    n.ev_id,
    n.aircraft_key,
    NULLIF(TRIM(n.narr_cause), '') AS probable_cause
FROM raw.avall_narratives AS n
WHERE EXISTS (
    SELECT 1 FROM clean.heli_accident AS a
    WHERE a.ev_id = n.ev_id AND a.aircraft_key = n.aircraft_key
);
ALTER TABLE clean.heli_narrative ADD PRIMARY KEY (ev_id, aircraft_key);
COMMENT ON TABLE clean.heli_narrative IS
'NTSB probable-cause text for helicopters in clean.heli_accident.';
