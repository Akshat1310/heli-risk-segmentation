-- Public-use helicopter accidents per year, 2005-2024: COUNTS ONLY, for the Q4
-- replication. Our scope excludes public aircraft (USHST definition), but Saleh et al.'s
-- 2005-2015 dataset size (1,628 accidents) matches our count only once public-use
-- accidents are added (decision D-014). Same filters as clean.v_heli_scope otherwise:
-- U.S., accident (not incident), manned, not amateur-built; military (ARMF) and foreign
-- air carriers (129) stay out.
DROP TABLE IF EXISTS clean.heli_public_use_counts CASCADE;
CREATE TABLE clean.heli_public_use_counts AS
WITH
avall AS (
    SELECT
        e.ev_year::INTEGER AS year,
        TRIM(e.ev_highest_injury) = 'FATL' AS is_fatal
    FROM raw.avall_aircraft AS a
    INNER JOIN raw.avall_events AS e ON a.ev_id = e.ev_id
    WHERE
        TRIM(a.acft_category) = 'HELI'
        AND TRIM(e.ev_type) = 'ACC'
        AND TRIM(e.ev_country) = 'USA'
        AND NOT COALESCE(a.unmanned, FALSE)
        AND NOT COALESCE(TRIM(a.homebuilt) = 'Y', FALSE)
        AND (
            COALESCE(TRIM(a.far_part), '') IN ('PUBU', 'PUBF', 'PUBL', 'PUBS')
            OR COALESCE(TRIM(a.type_fly), '') IN ('PUBU', 'PUBF', 'PUBL', 'PUBS')
        )
        AND COALESCE(TRIM(a.far_part), '') NOT IN ('ARMF', '129')
),

pre2008 AS (
    SELECT
        e.ev_year::INTEGER AS year,
        TRIM(e.ev_highest_injury) = 'FATL' AS is_fatal
    FROM raw.pre2008_aircraft AS a
    INNER JOIN raw.pre2008_events AS e ON a.ev_id = e.ev_id
    WHERE
        e.ev_year BETWEEN 2005 AND 2007
        AND TRIM(a.acft_category) = 'HELI'
        AND TRIM(e.ev_type) = 'ACC'
        AND TRIM(e.ev_country) = 'USA'
        AND NOT COALESCE(a.unmanned, FALSE)
        AND NOT COALESCE(TRIM(a.homebuilt) = 'Y', FALSE)
        AND (
            COALESCE(TRIM(a.far_part), '') IN ('PUBU', 'PUBF', 'PUBL', 'PUBS')
            OR COALESCE(TRIM(a.type_fly), '') IN ('PUBU', 'PUBF', 'PUBL', 'PUBS')
        )
        AND COALESCE(TRIM(a.far_part), '') NOT IN ('ARMF', '129')
        -- anti-join: an event in both files is taken from avall only
        AND NOT EXISTS (
            SELECT 1 FROM raw.avall_events AS v
            WHERE v.ev_id = a.ev_id
        )
),

all_years AS (
    SELECT
        year,
        is_fatal
    FROM avall
    UNION ALL
    SELECT
        year,
        is_fatal
    FROM pre2008
)

SELECT
    year,
    COUNT(*) AS public_use_accidents,
    COUNT(*) FILTER (WHERE is_fatal) AS public_use_fatal
FROM all_years
WHERE year BETWEEN 2005 AND 2024
GROUP BY year;

ALTER TABLE clean.heli_public_use_counts ADD PRIMARY KEY (year);
COMMENT ON TABLE clean.heli_public_use_counts IS
'Public-use helicopter accidents per year 2005-2024 (counts only; Q4 replication, D-014).';
