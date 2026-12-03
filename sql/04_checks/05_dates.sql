--accident date must be in the year NTSB recorded it.
--mismatch would put the accident date in a different year
-- than the year the NTSB recorded it, which is impossible.
SELECT
    'every ev_date falls in its ev_year' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'accidents whose date and year disagree' AS detail
FROM clean.heli_accident
WHERE EXTRACT(YEAR FROM ev_date) <> ev_year;
