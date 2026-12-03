--accident date must be in the year NTSB recorded it.
--mismatch would put the accident date in a different year
-- than the year the NTSB recorded it, which is impossible.
SELECT
    'every ev_date falls in its ev_year' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'accidents whose date and year disagree' AS detail
FROM clean.heli_accident
WHERE EXTRACT(YEAR FROM ev_date) <> ev_year
UNION ALL
-- The study table must stop at 2024: later years have no FAA hours and
-- belong in clean.heli_accident_prelim.
SELECT
    'no accident after 2024 in the study table' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    '2025+ accidents must be in heli_accident_prelim' AS detail
FROM clean.heli_accident
WHERE ev_year > 2024;
