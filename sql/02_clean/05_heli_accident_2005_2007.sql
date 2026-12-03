-- 2005-2007 accidents from Pre2008.mdb, ONLY for the Q4 replication of Saleh et al.
-- Older coding regime: we use counts, fatal flag, experimental flag and mission, nothing
-- from findings or cause codes. Same scope filter and crosswalk as clean.v_heli_scope.
DROP TABLE IF EXISTS clean.heli_accident_2005_2007 CASCADE;
CREATE TABLE clean.heli_accident_2005_2007 AS
WITH
pre AS (
    SELECT
        a.ev_id,
        a.aircraft_key,
        e.ev_year,
        TRIM(a.far_part) AS far_part,
        TRIM(a.type_fly) AS type_fly,
        TRIM(a.air_medical) AS air_medical,
        TRIM(a.site_seeing) AS site_seeing,
        COALESCE(TRIM(a.homebuilt) = 'Y', FALSE) AS is_experimental,
        TRIM(e.ev_highest_injury) = 'FATL' AS is_fatal
    FROM raw.pre2008_aircraft AS a
    INNER JOIN raw.pre2008_events AS e ON a.ev_id = e.ev_id
    WHERE
        e.ev_year BETWEEN 2005 AND 2007
        AND TRIM(a.acft_category) = 'HELI'
        AND TRIM(e.ev_type) = 'ACC'
        AND TRIM(e.ev_country) = 'USA'
        AND COALESCE(TRIM(a.far_part), '') NOT IN ('PUBU', 'PUBF', 'PUBL', 'PUBS', 'ARMF', '129')
        AND COALESCE(TRIM(a.type_fly), '') NOT IN ('PUBU', 'PUBF', 'PUBL', 'PUBS')
        AND NOT COALESCE(a.unmanned, FALSE)
),

-- anti-join: an event id present in both files is taken from avall only
not_in_avall AS (
    SELECT p.*
    FROM pre AS p
    WHERE NOT EXISTS (
        SELECT 1 FROM raw.avall_events AS v
        WHERE v.ev_id = p.ev_id
    )
),

eng AS (
    SELECT
        ev_id,
        aircraft_key,
        TRIM(eng_type) AS eng_type
    FROM raw.pre2008_engines
    WHERE eng_no = 1
)

SELECT
    p.ev_id,
    p.aircraft_key,
    p.ev_year,
    p.far_part,
    p.type_fly,
    p.air_medical,
    p.site_seeing,
    COALESCE(m.mission_segment, 'UNMAPPED') AS mission_segment,
    p.is_experimental,
    NOT p.is_experimental AS in_rate_scope,
    CASE
        WHEN g.eng_type = 'REC' THEN 'PISTON'
        WHEN g.eng_type IN ('TS', 'TP', 'TJ', 'TF') THEN 'TURBINE'
        ELSE 'UNKNOWN'
    END AS engine_type,
    p.is_fatal
FROM not_in_avall AS p
LEFT JOIN eng AS g ON p.ev_id = g.ev_id AND p.aircraft_key = g.aircraft_key
LEFT JOIN LATERAL (
    SELECT r.mission_segment
    FROM clean.ref_mission_rule AS r
    WHERE
        (r.far_part = '*' OR r.far_part = COALESCE(p.far_part, ''))
        AND (r.type_fly = '*' OR r.type_fly = COALESCE(p.type_fly, ''))
        AND (r.air_medical = '*' OR r.air_medical = COALESCE(p.air_medical, ''))
        AND (r.site_seeing = '*' OR r.site_seeing = COALESCE(p.site_seeing, ''))
    ORDER BY r.rule_order
    LIMIT 1
) AS m ON TRUE;

ALTER TABLE clean.heli_accident_2005_2007 ADD PRIMARY KEY (ev_id, aircraft_key);
COMMENT ON TABLE clean.heli_accident_2005_2007 IS
'2005-2007 helicopter accidents (Pre2008.mdb): counts and fatal flag for the Q4 replication only.';
