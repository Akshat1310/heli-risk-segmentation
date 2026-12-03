-- Preliminary 2025+ accident counts by year and mission, for the dashboard.
-- Counts only: these years are never used in rates or models.
DROP VIEW IF EXISTS mart.v_prelim_counts;
CREATE VIEW mart.v_prelim_counts AS
SELECT
    ev_year AS year,
    mission_segment AS mission_key,
    COUNT(*) AS accidents,
    COUNT(*) FILTER (WHERE is_fatal) AS fatal_accidents,
    COUNT(*) FILTER (WHERE has_findings) AS with_findings
FROM clean.heli_accident_prelim
GROUP BY ev_year, mission_segment;

COMMENT ON VIEW mart.v_prelim_counts IS
'PRELIMINARY 2025+ helicopter accident counts by year and mission; never used in rates.';
