-- Phase 5: one row per mission with every rate the underwriting calculator and the
-- Power BI report show (decisions D-016, D-017, D-020).
--
-- These views read tables that `python -m heli analysis` writes (mart.rate_estimates,
-- mart.frequency_severity, mart.hull_liability_rates, mart.credibility_rates), so they
-- live in sql/06_outputs and are rebuilt at the end of `analysis`, not by `build-mart`.
--
-- Rate choice (D-016): each mission's OWN rate with its 95% interval is the pricing
-- rate. The interval is the Monte Carlo one (Garwood exact Poisson + FAA survey error on
-- the hours), the wider and more honest of the two; Garwood is kept for comparison.
-- Classical credibility (90% / +-5%) gives Z and a credibility-weighted rate, shown only
-- as a "thin data" flag and a benchmark, never used to price.

DROP VIEW IF EXISTS mart.v_mission_rate_card CASCADE;
CREATE VIEW mart.v_mission_rate_card AS
WITH
own AS (
    -- Phase 3 rates: full period, primary variant, one row per mission x measure
    SELECT
        mission_key,
        period,
        hours,
        se_pct AS hours_se_pct,
        MAX(events) FILTER (WHERE measure = 'accidents') AS accidents,
        MAX(events) FILTER (WHERE measure = 'fatal_accidents') AS fatal_accidents,
        MAX(rate_per_100k) FILTER (WHERE measure = 'accidents') AS accident_rate,
        MAX(mc_lower) FILTER (WHERE measure = 'accidents') AS accident_lower,
        MAX(mc_upper) FILTER (WHERE measure = 'accidents') AS accident_upper,
        MAX(garwood_lower) FILTER (WHERE measure = 'accidents') AS accident_garwood_lower,
        MAX(garwood_upper) FILTER (WHERE measure = 'accidents') AS accident_garwood_upper,
        MAX(rate_per_100k) FILTER (WHERE measure = 'fatal_accidents') AS fatal_rate,
        MAX(mc_lower) FILTER (WHERE measure = 'fatal_accidents') AS fatal_lower,
        MAX(mc_upper) FILTER (WHERE measure = 'fatal_accidents') AS fatal_upper
    FROM mart.rate_estimates
    WHERE
        scope = 'mission'
        AND variant = 'primary'
        AND period = '2008-2024 (excl. 2011)'
    GROUP BY mission_key, period, hours, se_pct
),

portfolio AS (
    -- all-mission rates over the same years: the "average helicopter hour"
    SELECT
        MAX(rate_per_100k) FILTER (WHERE measure = 'accidents') AS portfolio_accident_rate,
        MAX(rate_per_100k) FILTER (WHERE measure = 'fatal_accidents') AS portfolio_fatal_rate
    FROM mart.rate_estimates
    WHERE
        scope = 'all_missions'
        AND variant = 'primary'
        AND period = '2008-2024 (excl. 2011)'
),

hull_people AS (
    -- Phase 4b (D-017): hull loss = helicopters destroyed; fatalities onboard
    SELECT
        mission_key,
        MAX(events) FILTER (WHERE measure = 'hull_loss') AS destroyed,
        MAX(rate_per_100k) FILTER (WHERE measure = 'hull_loss') AS hull_loss_rate,
        MAX(mc_lower) FILTER (WHERE measure = 'hull_loss') AS hull_loss_lower,
        MAX(mc_upper) FILTER (WHERE measure = 'hull_loss') AS hull_loss_upper,
        MAX(events) FILTER (WHERE measure = 'fatalities') AS fatalities,
        MAX(rate_per_100k) FILTER (WHERE measure = 'fatalities') AS fatalities_rate,
        MAX(mc_lower) FILTER (WHERE measure = 'fatalities') AS fatalities_lower,
        MAX(mc_upper) FILTER (WHERE measure = 'fatalities') AS fatalities_upper
    FROM mart.hull_liability_rates
    WHERE mission_key <> 'ALL'
    GROUP BY mission_key
),

severity AS (
    -- Phase 4: P(fatal | accident), exact (Clopper-Pearson) interval, stored in percent
    SELECT
        mission_key,
        pct_fatal / 100.0 AS share_fatal,
        pct_fatal_lower / 100.0 AS share_fatal_lower,
        pct_fatal_upper / 100.0 AS share_fatal_upper
    FROM mart.frequency_severity
),

cred AS (
    -- limited-fluctuation credibility: classical standard = benchmark, looser = flag
    SELECT
        mission_key,
        MAX(z) FILTER (
            WHERE measure = 'accidents' AND is_primary_standard
        ) AS z_classical_accidents,
        MAX(z) FILTER (
            WHERE measure = 'fatal_accidents' AND is_primary_standard
        ) AS z_classical_fatal,
        MAX(z) FILTER (
            WHERE measure = 'accidents' AND NOT is_primary_standard
        ) AS z_looser_accidents,
        MAX(credibility_rate_per_100k) FILTER (
            WHERE measure = 'accidents' AND is_primary_standard
        ) AS benchmark_accident_rate,
        MAX(credibility_rate_per_100k) FILTER (
            WHERE measure = 'fatal_accidents' AND is_primary_standard
        ) AS benchmark_fatal_rate
    FROM mart.credibility_rates
    GROUP BY mission_key
)

SELECT
    d.sort_order,
    o.mission_key,
    d.mission_name,
    o.period,
    o.accidents,
    o.fatal_accidents,
    h.destroyed,
    h.fatalities,
    o.hours,
    o.hours_se_pct,
    -- frequency (pricing rates, per 100,000 flight hours)
    o.accident_rate,
    o.accident_lower,
    o.accident_upper,
    o.accident_garwood_lower,
    o.accident_garwood_upper,
    o.fatal_rate,
    o.fatal_lower,
    o.fatal_upper,
    h.hull_loss_rate,
    h.hull_loss_lower,
    h.hull_loss_upper,
    h.fatalities_rate,
    h.fatalities_lower,
    h.fatalities_upper,
    -- severity
    s.share_fatal,
    s.share_fatal_lower,
    s.share_fatal_upper,
    -- credibility: flag and benchmark only (D-016)
    c.z_classical_accidents,
    c.z_classical_fatal,
    c.benchmark_accident_rate,
    c.benchmark_fatal_rate,
    -- D-020: "adequate" = full credibility under the looser standard (n >= 271
    -- accidents, i.e. +-10% at 90%); everything else is flagged thin.
    CASE
        WHEN c.z_looser_accidents >= 1 THEN 'Adequate (>= 271 accidents)'
        ELSE 'Thin: use the interval, not only the rate'
    END AS data_flag,
    -- comparison with the average helicopter hour
    p.portfolio_accident_rate,
    p.portfolio_fatal_rate,
    o.accident_rate / p.portfolio_accident_rate AS accident_rate_vs_portfolio,
    RANK() OVER (ORDER BY o.accident_rate DESC) AS accident_rate_rank,
    RANK() OVER (ORDER BY o.fatal_rate DESC) AS fatal_rate_rank
FROM own AS o
INNER JOIN mart.dim_mission AS d ON o.mission_key = d.mission_key
INNER JOIN hull_people AS h ON o.mission_key = h.mission_key
INNER JOIN severity AS s ON o.mission_key = s.mission_key
INNER JOIN cred AS c ON o.mission_key = c.mission_key
CROSS JOIN portfolio AS p;
COMMENT ON VIEW mart.v_mission_rate_card IS
'One row per mission: own rates per 100k h with 95% MC intervals (accidents, fatal, hull '
'loss, fatalities), P(fatal), classical Z and credibility benchmark, data flag (D-016/D-020).';
