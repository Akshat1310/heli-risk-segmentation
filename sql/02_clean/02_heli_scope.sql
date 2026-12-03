-- One row per helicopter per accident, ALL avall years (2008 -> latest), decoded.
-- clean.heli_accident (2008-2024) and clean.heli_accident_prelim (2025+) are cut from it.
--
-- Scope (same definition as USHST: U.S.-registered civil helicopters, accidents in the
-- U.S. and its territories incl. offshore, not public aircraft):
--   acft_category = HELI, ev_type = ACC (accident, not incident), ev_country = USA,
--   far_part not public use / armed forces / foreign air carrier (Part 129),
--   type_fly not public use, not unmanned.
--
-- Step A stores the filtered rows in a small table and collects statistics (ANALYZE).
-- Without it PostgreSQL guesses ~1 row for the TRIM()-based filter and picks plans that
-- re-scan the 417k-row flight-time table once per helicopter (minutes instead of seconds).

-- A. filter (codes trimmed: NTSB pads some codes with spaces)
DROP TABLE IF EXISTS clean.heli_scope_base CASCADE;
CREATE TABLE clean.heli_scope_base AS
WITH
aircraft AS (
    SELECT
        a.ev_id,
        a.aircraft_key,
        TRIM(a.regis_no) AS regis_no,
        TRIM(a.acft_category) AS acft_category,
        TRIM(a.far_part) AS far_part,
        TRIM(a.type_fly) AS type_fly,
        TRIM(a.air_medical) AS air_medical,
        TRIM(a.site_seeing) AS site_seeing,
        TRIM(a.med_type_flight) AS med_type_flight,
        TRIM(a.homebuilt) AS homebuilt,
        TRIM(a.damage) AS damage,
        TRIM(a.acft_fire) AS acft_fire,
        UPPER(TRIM(a.acft_make)) AS acft_make,
        UPPER(TRIM(a.acft_model)) AS acft_model,
        a.num_eng,
        COALESCE(a.unmanned, FALSE) AS unmanned
    FROM raw.avall_aircraft AS a
),

events AS (
    SELECT
        e.ev_id,
        TRIM(e.ntsb_no) AS ntsb_no,
        TRIM(e.ev_type) AS ev_type,
        e.ev_date::DATE AS ev_date,
        e.ev_year,
        e.ev_month,
        TRIM(e.ev_state) AS ev_state,
        TRIM(e.ev_country) AS ev_country,
        TRIM(e.light_cond) AS light_cond,
        UPPER(TRIM(e.wx_cond_basic)) AS wx_cond_basic,
        TRIM(e.ev_highest_injury) AS ev_highest_injury,
        e.inj_tot_f,
        e.inj_f_grnd
    FROM raw.avall_events AS e
)

SELECT
    a.*,
    e.ntsb_no,
    e.ev_date,
    e.ev_year,
    e.ev_month,
    e.ev_state,
    e.light_cond,
    e.wx_cond_basic,
    e.ev_highest_injury,
    e.inj_tot_f,
    e.inj_f_grnd
FROM aircraft AS a
INNER JOIN events AS e ON a.ev_id = e.ev_id
WHERE
    a.acft_category = 'HELI'
    AND e.ev_type = 'ACC'
    AND e.ev_country = 'USA'
    AND COALESCE(a.far_part, '') NOT IN ('PUBU', 'PUBF', 'PUBL', 'PUBS', 'ARMF', '129')
    AND COALESCE(a.type_fly, '') NOT IN ('PUBU', 'PUBF', 'PUBL', 'PUBS')
    AND NOT a.unmanned;

ALTER TABLE clean.heli_scope_base ADD PRIMARY KEY (ev_id, aircraft_key);
ANALYZE clean.heli_scope_base;
COMMENT ON TABLE clean.heli_scope_base IS
'Step A of clean.v_heli_scope: in-scope helicopter accidents, trimmed codes, not decoded.';

-- B. decode (each step is one CTE so it can be read and checked on its own)
DROP VIEW IF EXISTS clean.v_heli_scope CASCADE;
CREATE VIEW clean.v_heli_scope AS
WITH

-- 3. engine type of engine no. 1 (no helicopter in scope mixes engine types)
engine AS (
    SELECT
        g.ev_id,
        g.aircraft_key,
        TRIM(g.eng_type) AS eng_type
    FROM raw.avall_engines AS g
    WHERE g.eng_no = 1
),

-- 3b. fallback when the engine record is missing: the one engine type recorded for the
--     same make + model in any other helicopter record (only if that type is unique)
make_model_engine AS (
    SELECT
        a.acft_make,
        a.acft_model,
        MIN(g.eng_type) AS eng_type
    FROM (
        SELECT
            ev_id,
            aircraft_key,
            UPPER(TRIM(acft_make)) AS acft_make,
            UPPER(TRIM(acft_model)) AS acft_model
        FROM raw.avall_aircraft
        WHERE TRIM(acft_category) = 'HELI'
    ) AS a
    INNER JOIN engine AS g
        ON a.ev_id = g.ev_id AND a.aircraft_key = g.aircraft_key
    WHERE g.eng_type IN ('REC', 'TS')
    GROUP BY a.acft_make, a.acft_model
    HAVING COUNT(DISTINCT g.eng_type) = 1
),

-- 4. the defining event (exactly one per helicopter in NTSB's sequence of events)
defining AS (
    SELECT
        s.ev_id,
        s.aircraft_key,
        TRIM(s.phase_no) AS phase_code,
        TRIM(s.eventsoe_no) AS occurrence_code,
        TRIM(s.occurrence_description) AS defining_event_text
    FROM raw.avall_events_sequence AS s
    WHERE s.defining_ev
),

-- 5. people on board who died, per helicopter (injury table; excludes ground victims)
onboard AS (
    SELECT
        i.ev_id,
        i.aircraft_key,
        SUM(i.inj_person_count) FILTER (WHERE TRIM(i.injury_level) = 'FATL') AS fatal_onboard,
        SUM(i.inj_person_count) FILTER (WHERE TRIM(i.injury_level) = 'SERS') AS serious_onboard,
        SUM(i.inj_person_count) FILTER (WHERE TRIM(i.injury_level) = 'TOTL') AS persons_onboard
    FROM raw.avall_injury AS i
    GROUP BY i.ev_id, i.aircraft_key
),

-- 6. pilot in command = crew member no. 1 when that person is a pilot (decision D-006)
pic AS (
    SELECT
        c.ev_id,
        c.aircraft_key,
        c.crew_no,
        TRIM(c.crew_category) AS crew_category,
        c.crew_age
    FROM raw.avall_flight_crew AS c
    WHERE
        c.crew_no = 1
        AND TRIM(c.crew_category) IN ('PLT', 'FLTI', 'DSTU', 'KPLT', 'CPLT')
),

pic_hours AS (
    SELECT
        f.ev_id,
        f.aircraft_key,
        f.crew_no,
        MAX(f.flight_hours) FILTER (
            WHERE TRIM(f.flight_type) = 'TOTL' AND TRIM(f.flight_craft) = 'ALL'
        ) AS total_hours,
        MAX(f.flight_hours) FILTER (
            WHERE TRIM(f.flight_type) = 'TOTL' AND TRIM(f.flight_craft) = 'MAKE'
        ) AS make_model_hours,
        MAX(f.flight_hours) FILTER (
            WHERE TRIM(f.flight_type) = 'TOTL' AND TRIM(f.flight_craft) = 'ROTO'
        ) AS rotorcraft_hours
    FROM raw.avall_flight_time AS f
    INNER JOIN clean.heli_scope_base AS b
        ON f.ev_id = b.ev_id AND f.aircraft_key = b.aircraft_key
    WHERE f.crew_no = 1
    GROUP BY f.ev_id, f.aircraft_key, f.crew_no
),

-- 7. investigation status: has NTSB recorded findings / a probable cause yet?
findings AS (
    SELECT
        ev_id,
        aircraft_key,
        COUNT(*) AS n_findings
    FROM raw.avall_findings
    GROUP BY ev_id, aircraft_key
)

-- 9. assemble and decode
SELECT
    s.ev_id,
    s.aircraft_key,
    s.ntsb_no,
    s.regis_no,
    s.ev_date,
    s.ev_year,
    s.ev_month,
    s.ev_state,
    -- ev_state not in NTSB's 50-state + DC list = territory or offshore (PR, GM, PO, CB ...)
    st.state IS NULL AS is_territory_or_offshore,
    s.far_part,
    s.type_fly,
    s.air_medical,
    s.site_seeing,
    s.med_type_flight,
    COALESCE(m.mission_segment, 'UNMAPPED') AS mission_segment,
    m.rule_order AS crosswalk_rule,
    s.acft_make,
    s.acft_model,
    s.num_eng,
    COALESCE(s.homebuilt = 'Y', FALSE) AS is_experimental,
    -- decision D-001: experimental helicopters are left out of every rate
    NOT COALESCE(s.homebuilt = 'Y', FALSE) AS in_rate_scope,
    CASE
        WHEN COALESCE(g.eng_type, mm.eng_type) = 'REC' THEN 'PISTON'
        WHEN COALESCE(g.eng_type, mm.eng_type) IN ('TS', 'TP', 'TJ', 'TF') THEN 'TURBINE'
        ELSE 'UNKNOWN'
    END AS engine_type,
    CASE
        WHEN g.eng_type IN ('REC', 'TS', 'TP', 'TJ', 'TF') THEN 'engines table'
        WHEN mm.eng_type IS NOT NULL THEN 'make/model lookup'
        ELSE 'unknown'
    END AS engine_type_source,
    s.ev_highest_injury,
    s.ev_highest_injury = 'FATL' AS is_fatal,
    s.ev_highest_injury = 'SERS' AS is_serious,
    s.damage,
    s.damage = 'DEST' AS is_destroyed,
    COALESCE(o.fatal_onboard, 0) AS fatalities_onboard,
    COALESCE(o.serious_onboard, 0) AS serious_injuries_onboard,
    o.persons_onboard,
    s.inj_tot_f AS event_fatalities,
    s.inj_f_grnd AS ground_fatalities,
    s.acft_fire,
    -- post-crash fire: fire on the ground (after impact) or both in flight and on ground
    CASE
        WHEN s.acft_fire IN ('GRD', 'BOTH') THEN TRUE
        WHEN s.acft_fire IN ('NONE', 'IFLT') THEN FALSE
    END AS post_crash_fire,
    s.light_cond,
    CASE
        WHEN s.light_cond = 'DAYL' THEN 'DAY'
        WHEN s.light_cond IN ('DAWN', 'DUSK') THEN 'TWILIGHT'
        WHEN s.light_cond IN ('NITE', 'NDRK', 'NBRT') THEN 'NIGHT'
        ELSE 'UNKNOWN'
    END AS light_group,
    CASE WHEN s.wx_cond_basic IN ('VMC', 'IMC') THEN s.wx_cond_basic ELSE 'UNKNOWN' END
        AS weather,
    d.phase_code,
    COALESCE(ph.phase_group, 'OTHER_UNKNOWN') AS phase_group,
    d.occurrence_code AS defining_event_code,
    COALESCE(oc.event_group, 'OTHER_UNKNOWN') AS defining_event_group,
    d.defining_event_text,
    p.crew_category AS pic_category,
    p.crew_age AS pic_age,
    -- 999999 and other impossible values are NTSB placeholders, not real hours
    CASE WHEN h.total_hours BETWEEN 0 AND 60000 THEN h.total_hours END AS pic_total_hours,
    CASE WHEN h.make_model_hours BETWEEN 0 AND 60000 THEN h.make_model_hours END
        AS pic_make_model_hours,
    CASE WHEN h.rotorcraft_hours BETWEEN 0 AND 60000 THEN h.rotorcraft_hours END
        AS pic_rotorcraft_hours,
    COALESCE(f.n_findings, 0) AS n_findings,
    COALESCE(f.n_findings, 0) > 0 AS has_findings,
    COUNT(*) OVER (PARTITION BY s.ev_id) AS n_helicopters_in_event
FROM clean.heli_scope_base AS s
-- 8. mission segment: first crosswalk rule (lowest rule_order) whose keys all match
LEFT JOIN LATERAL (
    SELECT
        r.mission_segment,
        r.rule_order
    FROM clean.ref_mission_rule AS r
    WHERE
        (r.far_part = '*' OR r.far_part = COALESCE(s.far_part, ''))
        AND (r.type_fly = '*' OR r.type_fly = COALESCE(s.type_fly, ''))
        AND (r.air_medical = '*' OR r.air_medical = COALESCE(s.air_medical, ''))
        AND (r.site_seeing = '*' OR r.site_seeing = COALESCE(s.site_seeing, ''))
    ORDER BY r.rule_order
    LIMIT 1
) AS m ON TRUE
LEFT JOIN engine AS g ON s.ev_id = g.ev_id AND s.aircraft_key = g.aircraft_key
LEFT JOIN make_model_engine AS mm
    ON s.acft_make = mm.acft_make AND s.acft_model = mm.acft_model
LEFT JOIN defining AS d ON s.ev_id = d.ev_id AND s.aircraft_key = d.aircraft_key
LEFT JOIN clean.ref_phase AS ph ON d.phase_code = ph.phase_code
LEFT JOIN clean.ref_occurrence AS oc ON d.occurrence_code = oc.occurrence_code
LEFT JOIN onboard AS o ON s.ev_id = o.ev_id AND s.aircraft_key = o.aircraft_key
LEFT JOIN pic AS p ON s.ev_id = p.ev_id AND s.aircraft_key = p.aircraft_key
LEFT JOIN pic_hours AS h
    ON p.ev_id = h.ev_id AND p.aircraft_key = h.aircraft_key AND p.crew_no = h.crew_no
LEFT JOIN findings AS f ON s.ev_id = f.ev_id AND s.aircraft_key = f.aircraft_key
LEFT JOIN raw.avall_states AS st ON s.ev_state = TRIM(st.state);

COMMENT ON VIEW clean.v_heli_scope IS
'U.S. civil helicopter accidents, all avall years, one row per helicopter per event, decoded.';
