-- Duplicate keys and orphans (anti-joins: rows whose parent does not exist).
SELECT
    'duplicate (ev_id, aircraft_key) in raw.avall_aircraft' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'duplicated key groups' AS detail
FROM (
    SELECT
        ev_id,
        aircraft_key
    FROM raw.avall_aircraft
    GROUP BY ev_id, aircraft_key
    HAVING COUNT(*) > 1
) AS d
UNION ALL
SELECT
    'duplicate ev_id in raw.avall_events' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'duplicated ev_id' AS detail
FROM (
    SELECT ev_id FROM raw.avall_events
    GROUP BY ev_id
    HAVING COUNT(*) > 1
) AS d
UNION ALL
SELECT
    'helicopters with no / several defining events' AS check_name,
    COUNT(*) FILTER (WHERE n <> 1) AS n_bad,
    5 AS max_allowed,
    'expected exactly 1 per helicopter; ' || COUNT(*) FILTER (WHERE n = 0) || ' have none' AS detail
FROM (
    SELECT
        a.ev_id,
        a.aircraft_key,
        COUNT(s.occurrence_no) FILTER (WHERE s.is_defining_event) AS n
    FROM clean.heli_accident AS a
    LEFT JOIN clean.heli_sequence AS s
        ON a.ev_id = s.ev_id AND a.aircraft_key = s.aircraft_key
    GROUP BY a.ev_id, a.aircraft_key
) AS x
UNION ALL
SELECT
    'orphan crew rows (no accident)' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'clean.heli_crew rows without clean.heli_accident' AS detail
FROM clean.heli_crew AS c
WHERE
    NOT EXISTS (
        SELECT 1 FROM clean.heli_accident AS a
        WHERE a.ev_id = c.ev_id AND a.aircraft_key = c.aircraft_key
    )
UNION ALL
SELECT
    'orphan raw aircraft rows (no event)' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'raw.avall_aircraft rows whose ev_id is not in raw.avall_events' AS detail
FROM raw.avall_aircraft AS a
WHERE
    NOT EXISTS (
        SELECT 1 FROM raw.avall_events AS e
        WHERE e.ev_id = a.ev_id
    )
UNION ALL
SELECT
    'fact_accident mission not in dim_mission' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'includes UNMAPPED rows' AS detail
FROM mart.fact_accident AS f
WHERE
    NOT EXISTS (
        SELECT 1 FROM mart.dim_mission AS m
        WHERE m.mission_key = f.mission_key
    )
UNION ALL
SELECT
    'fact_exposure mission not in dim_mission' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'exposure rows with an unknown mission' AS detail
FROM mart.fact_exposure AS f
WHERE
    NOT EXISTS (
        SELECT 1 FROM mart.dim_mission AS m
        WHERE m.mission_key = f.mission_key
    )
UNION ALL
SELECT
    'dim_mission without any exposure' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'every segment must have hours' AS detail
FROM mart.dim_mission AS m
WHERE
    NOT EXISTS (
        SELECT 1 FROM mart.fact_exposure AS f
        WHERE f.mission_key = m.mission_key
    )
UNION ALL
SELECT
    'event ids in both avall and Pre2008 used twice' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'must be taken from avall only' AS detail
FROM clean.heli_accident_2005_2007 AS p
WHERE EXISTS (
    SELECT 1 FROM raw.avall_events AS e
    WHERE e.ev_id = p.ev_id
);
