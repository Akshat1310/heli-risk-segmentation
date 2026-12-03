-- Every 2005-2007 accident should get a mission segment. Three do not: NTSB recorded
-- their purpose of flight as UNK (unknown), so no crosswalk rule can place them. They
-- still count in the all-mission trend (Q4), only not in mission-level rates.
SELECT
    'UNMAPPED missions in 2005-2007 accidents (known: 3)' AS check_name,
    COUNT(*) AS n_bad,
    3 AS max_allowed,
    'Part 91 accidents with purpose of flight UNK' AS detail
FROM clean.heli_accident_2005_2007
WHERE mission_segment = 'UNMAPPED'
UNION ALL
-- Flight hours can never be negative.
SELECT
    'no negative pilot total hours' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'pilot-in-command total hours below zero' AS detail
FROM clean.heli_accident
WHERE pic_total_hours < 0;
