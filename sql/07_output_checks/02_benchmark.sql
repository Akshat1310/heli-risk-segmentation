-- Credibility weighting is Z x own rate + (1 - Z) x portfolio rate with 0 <= Z <= 1,
-- so the benchmark must lie between the two rates. Outside = a bug in credibility.
SELECT
    'credibility benchmark lies between own and portfolio rate' AS check_name,
    COUNT(*) AS n_bad,
    0 AS max_allowed,
    'Z-weighting must give a rate between the mission rate and the portfolio rate' AS detail
FROM mart.v_mission_rate_card
WHERE
    benchmark_accident_rate
    NOT BETWEEN LEAST(accident_rate, portfolio_accident_rate) - 1e-9
    AND GREATEST(accident_rate, portfolio_accident_rate) + 1e-9;
