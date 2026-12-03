-- Every rate-scope accident with a known engine type must fall in a
-- year x mission x engine cell that has FAA flight hours. Otherwise its
-- rate would divide by zero hours.
SELECT
    'every accident has hours in its exposure cell' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'known-engine accidents whose FAA cell has no hours' AS detail
FROM mart.fact_accident AS f
INNER JOIN mart.dim_year AS y ON f.year = y.year
WHERE
    f.in_rate_scope
    AND y.in_mission_rate_years
    AND f.engine_type_key <> 'UNKNOWN'
    AND NOT EXISTS (
        SELECT 1
        FROM mart.fact_exposure AS x
        WHERE
            f.year = x.year
            AND f.mission_key = x.mission_key
            AND f.engine_type_key = x.engine_type_key
            AND x.hours > 0
    );
