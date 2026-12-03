-- Checks on the Phase 5 output views (run at the end of `analysis`; a failure stops
-- the pipeline before Excel is written). Same format as sql/04_checks.
WITH
card_rows AS (
    SELECT COUNT(*) AS n FROM mart.v_mission_rate_card
),

mission_rows AS (
    SELECT COUNT(*) AS n FROM mart.dim_mission
),

pbi_accidents AS (
    -- accidents that enter a mission rate, as Power BI will count them
    SELECT
        mission_key,
        COUNT(*) AS accidents
    FROM mart.v_pbi_fact_accident
    WHERE counts_in_mission_rate
    GROUP BY mission_key
),

pbi_hours AS (
    SELECT
        mission_key,
        SUM(hours) AS hours
    FROM mart.v_pbi_fact_exposure
    GROUP BY mission_key
)

SELECT
    'rate card has one row per mission' AS check_name,
    ABS(c.n - m.n) AS n_bad,
    0 AS max_allowed,
    'mart.v_mission_rate_card rows must equal mart.dim_mission rows' AS detail
FROM card_rows AS c
CROSS JOIN mission_rows AS m
UNION ALL
SELECT
    'rate card has no missing rate or bound' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'every rate, interval bound, Z and benchmark must be filled' AS detail
FROM mart.v_mission_rate_card
WHERE
    accident_rate IS NULL OR accident_lower IS NULL OR accident_upper IS NULL
    OR fatal_rate IS NULL OR fatal_lower IS NULL OR fatal_upper IS NULL
    OR hull_loss_rate IS NULL OR hull_loss_lower IS NULL OR hull_loss_upper IS NULL
    OR fatalities_rate IS NULL OR fatalities_lower IS NULL OR fatalities_upper IS NULL
    OR z_classical_accidents IS NULL OR benchmark_accident_rate IS NULL
UNION ALL
SELECT
    'every rate lies inside its own interval' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'lower <= rate <= upper for accidents, fatal, hull loss, fatalities, P(fatal)' AS detail
FROM mart.v_mission_rate_card
WHERE
    NOT (accident_rate BETWEEN accident_lower AND accident_upper)
    OR NOT (fatal_rate BETWEEN fatal_lower AND fatal_upper)
    OR NOT (hull_loss_rate BETWEEN hull_loss_lower AND hull_loss_upper)
    OR NOT (fatalities_rate BETWEEN fatalities_lower AND fatalities_upper)
    OR NOT (share_fatal BETWEEN share_fatal_lower AND share_fatal_upper)
UNION ALL
SELECT
    'rate card counts match the Phase 3 rate view' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'accidents, fatal accidents and hours must equal mart.v_rates_by_mission_window' AS detail
FROM mart.v_mission_rate_card AS c
INNER JOIN mart.v_rates_by_mission_window AS w
    ON c.mission_key = w.mission_key AND c.period = w.period
WHERE
    c.accidents <> w.accidents
    OR c.fatal_accidents <> w.fatal_accidents
    OR ABS(c.hours - w.hours) > 0.5
UNION ALL
SELECT
    'fatal and destroyed never exceed accidents' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'fatal_accidents and destroyed must be <= accidents in each mission' AS detail
FROM mart.v_mission_rate_card
WHERE fatal_accidents > accidents OR destroyed > accidents
UNION ALL
SELECT
    'Power BI facts agree with the rate card' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'per mission: rate-year accidents in v_pbi_fact_accident and hours in '
    || 'v_pbi_fact_exposure must equal the rate card' AS detail
FROM mart.v_mission_rate_card AS c
LEFT JOIN pbi_accidents AS a ON c.mission_key = a.mission_key
LEFT JOIN pbi_hours AS e ON c.mission_key = e.mission_key
WHERE
    a.accidents IS DISTINCT FROM c.accidents
    OR ABS(e.hours - c.hours) > 0.5
    OR e.hours IS NULL;
