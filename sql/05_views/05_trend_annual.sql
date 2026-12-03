-- Q4 trend: all-mission accidents and FAA rotorcraft hours per year, 2005-2024.
-- 2005-2007 come from Pre2008.mdb (counts and fatal flag only); 2008-2024 from avall.
-- Experimental helicopters are excluded from the primary counts (D-001; Saleh et al.
-- also removed them) and kept in a separate column for the sensitivity check.
-- 2011 hours = FAA Aerospace Forecast estimate (is_survey_year = FALSE, D-003).
DROP VIEW IF EXISTS mart.v_trend_annual CASCADE;
CREATE VIEW mart.v_trend_annual AS
WITH
accidents AS (
    SELECT
        ev_year AS year,
        in_rate_scope,
        is_fatal
    FROM clean.heli_accident_2005_2007
    UNION ALL
    SELECT
        year,
        in_rate_scope,
        is_fatal
    FROM mart.fact_accident
),

counts AS (
    SELECT
        year,
        COUNT(*) FILTER (WHERE in_rate_scope) AS accidents,
        COUNT(*) FILTER (WHERE in_rate_scope AND is_fatal) AS fatal_accidents,
        COUNT(*) AS accidents_incl_experimental,
        COUNT(*) FILTER (WHERE is_fatal) AS fatal_incl_experimental
    FROM accidents
    GROUP BY year
)

SELECT
    e.year,
    c.accidents,
    c.fatal_accidents,
    c.accidents_incl_experimental,
    c.fatal_incl_experimental,
    -- replication variant (D-014): public-use accidents added back
    c.accidents + COALESCE(p.public_use_accidents, 0) AS accidents_incl_public_use,
    c.fatal_accidents + COALESCE(p.public_use_fatal, 0) AS fatal_incl_public_use,
    e.rotorcraft_hours AS hours,
    e.rotorcraft_se_hours AS se_hours,
    e.is_survey_year,
    e.year - 2016 AS year_centred_2016,
    -- interrupted time series terms: break after the 2016 USHST push (first post year 2017)
    (e.year >= 2017)::INTEGER AS post_2016,
    GREATEST(e.year - 2016, 0) AS years_after_2016,
    1e5 * c.accidents / e.rotorcraft_hours AS accident_rate_per_100k,
    1e5 * c.fatal_accidents / e.rotorcraft_hours AS fatal_rate_per_100k
FROM mart.fact_exposure_annual AS e
INNER JOIN counts AS c ON e.year = c.year
LEFT JOIN clean.heli_public_use_counts AS p ON e.year = p.year;
COMMENT ON VIEW mart.v_trend_annual IS
'All-mission accidents and FAA rotorcraft hours by year 2005-2024 for the Q4 trend; '
'2011 hours are a forecast estimate (is_survey_year = FALSE).';
