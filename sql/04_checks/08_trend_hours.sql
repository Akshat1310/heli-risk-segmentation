-- The trend (Q4) uses one non-survey year: 2011, from the FAA Aerospace
-- Forecast (D-003). Any other year without survey hours, or 2011 losing
-- its flag, would silently change the trend.
SELECT
    'only 2011 has forecast (non-survey) hours' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'is_survey_year must be FALSE for 2011 and TRUE for every other year' AS detail
FROM mart.fact_exposure_annual
WHERE is_survey_year IS DISTINCT FROM (year <> 2011)
UNION ALL
SELECT
    'every trend year 2005-2024 has hours' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'rotorcraft_hours must not be NULL in mart.fact_exposure_annual' AS detail
FROM mart.fact_exposure_annual
WHERE rotorcraft_hours IS NULL;
