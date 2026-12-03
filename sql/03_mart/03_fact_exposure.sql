-- fact_exposure: grain = year x mission x engine type. FAA hours of the use categories
-- that make up each mission segment. Variances are stored so that standard errors can be
-- combined correctly (add variances, then take the square root), assuming independent
-- survey errors across categories and engine types.
DROP TABLE IF EXISTS mart.fact_exposure CASCADE;
CREATE TABLE mart.fact_exposure AS
SELECT
    h.year,
    c.mission_segment AS mission_key,
    h.engine_type AS engine_type_key,
    SUM(h.hours) AS hours,
    SUM(h.var_hours) AS var_hours,
    SQRT(SUM(h.var_hours)) AS se_hours,
    BOOL_OR(h.hours_source <> 'published') AS includes_derived_cells,
    STRING_AGG(
        h.use_category || ': ' || h.hours_source, '; ' ORDER BY h.use_category
    ) AS hours_source
FROM clean.faa_hours AS h
INNER JOIN clean.ref_mission_faa_category AS c ON h.use_category = c.use_category
GROUP BY h.year, c.mission_segment, h.engine_type;

ALTER TABLE mart.fact_exposure ADD PRIMARY KEY (year, mission_key, engine_type_key);
ALTER TABLE mart.fact_exposure
ADD FOREIGN KEY (year) REFERENCES mart.dim_year (year),
ADD FOREIGN KEY (mission_key) REFERENCES mart.dim_mission (mission_key),
ADD FOREIGN KEY (engine_type_key) REFERENCES mart.dim_engine_type (engine_type_key);

COMMENT ON TABLE mart.fact_exposure IS
'FAA rotorcraft hours by year x mission x engine (no 2011). Includes public-use hours: '
'FAA does not split public use by use category (D-002), so mission rates are biased low.';
COMMENT ON COLUMN mart.fact_exposure.var_hours IS
'Sampling variance of hours; sum it across rows, then take SQRT for the standard error.';

-- fact_exposure_annual: all-mission hours per year (a different grain: includes the
-- public-use split, which FAA publishes only at this level). 2011 has no survey: its
-- total is FAA's Aerospace Forecast estimate (D-003), flagged by is_survey_year = FALSE.
DROP TABLE IF EXISTS mart.fact_exposure_annual CASCADE;
CREATE TABLE mart.fact_exposure_annual AS
WITH
forecast AS (
    SELECT
        year,
        hours
    FROM clean.ref_faa_hours_2011_forecast
    WHERE engine_type = 'total'
)

SELECT
    y.year,
    COALESCE(a.rotorcraft_hours, f.hours) AS rotorcraft_hours,
    a.rotorcraft_se_hours,
    a.public_use_hours,
    a.public_use_se_hours,
    a.civil_hours_excl_public_use,
    a.civil_se_hours,
    ROUND((100 * a.public_use_hours / a.rotorcraft_hours)::NUMERIC, 1) AS public_use_pct,
    a.year IS NOT NULL AS is_survey_year,
    CASE
        WHEN a.year IS NULL AND f.year IS NOT NULL
            THEN 'No FAA survey for 2011: FAA Aerospace Forecast estimate, no SE (D-003)'
        WHEN a.year IS NULL THEN 'No hours'
        WHEN a.rotorcraft_total_derived THEN 'Total derived as piston + turbine'
        ELSE 'Published'
    END AS hours_note
FROM mart.dim_year AS y
LEFT JOIN clean.faa_hours_annual AS a ON y.year = a.year
LEFT JOIN forecast AS f ON y.year = f.year
WHERE y.year BETWEEN 2005 AND 2024;

ALTER TABLE mart.fact_exposure_annual ADD PRIMARY KEY (year);
ALTER TABLE mart.fact_exposure_annual ADD FOREIGN KEY (year) REFERENCES mart.dim_year (year);
COMMENT ON TABLE mart.fact_exposure_annual IS
'All-mission FAA rotorcraft hours per year, total and excluding public use (D-002). '
'2011 = Aerospace Forecast estimate (is_survey_year = FALSE, D-003).';
COMMENT ON COLUMN mart.fact_exposure_annual.is_survey_year IS
'TRUE = FAA survey measurement with SE; FALSE = 2011 forecast estimate (trend work only).';
