-- Phase 4 views: model-ready severity data (Q2, Q3) and the cause-mix table (6.7).
-- Severity needs no flight hours, so experimental helicopters are kept (D-001) and
-- every year 2008-2024 is used (2011 included). Collapsing rules are documented in
-- docs/decisions.md D-012 and are applied here, not in Python, so Power BI sees the
-- same groups as the models.

-- 1. One row per helicopter accident with the severity-model predictors.
DROP VIEW IF EXISTS mart.v_severity_model CASCADE;
CREATE VIEW mart.v_severity_model AS
WITH
base AS (
    SELECT
        f.ev_id,
        f.aircraft_key,
        f.year,
        f.mission_key,
        f.engine_type_key,
        f.is_fatal,
        f.is_experimental,
        f.in_rate_scope,
        f.post_crash_fire,
        f.pic_total_hours,
        f.pic_make_model_hours,
        f.phase_key,
        f.defining_event_key,
        SPLIT_PART(f.condition_key, '|', 1) AS light_group,
        SPLIT_PART(f.condition_key, '|', 2) AS weather
    FROM mart.fact_accident AS f
)

SELECT
    b.ev_id,
    b.aircraft_key,
    b.year,
    b.mission_key,
    b.engine_type_key,
    b.is_fatal::INTEGER AS fatal,
    b.is_experimental::INTEGER AS experimental,
    b.in_rate_scope,
    b.light_group,
    b.weather,
    -- night = NIGHT only; twilight (dawn/dusk) is its own level
    (b.light_group = 'NIGHT')::INTEGER AS night,
    (b.weather = 'IMC')::INTEGER AS imc,
    b.post_crash_fire,
    -- sparse phases (GROUND 110 accidents / 6 fatal, OTHER_UNKNOWN 14 / 4) are merged (D-012)
    CASE
        WHEN b.phase_key IN ('GROUND', 'OTHER_UNKNOWN') THEN 'GROUND_OTHER'
        ELSE b.phase_key
    END AS phase_model,
    b.pic_total_hours,
    b.pic_make_model_hours,
    -- log(1 + hours): hours are very skewed (median ~2,800 total, ~420 in type) and a few
    -- pilots have 0 hours in type, so log(hours) alone would be undefined
    LN(1 + b.pic_total_hours) AS log_pic_total,
    LN(1 + b.pic_make_model_hours) AS log_pic_in_type,
    -- rows the models cannot use in any version: unknown light, weather or engine type
    (
        b.light_group = 'UNKNOWN'
        OR b.weather = 'UNKNOWN'
        OR b.engine_type_key = 'UNKNOWN'
    ) AS has_unknown_condition
FROM base AS b;
COMMENT ON VIEW mart.v_severity_model IS
'Severity-model data: one row per helicopter accident 2008-2024 (incl. experimental), '
'collapsed phases, log pilot hours. Rules in decisions.md D-012.';

-- 2. Defining event x mission counts, with rare event groups merged so every expected
-- cell count is >= 5 (chi-square rule). The merge map is fixed here and its effect on
-- the expected counts is asserted in Python (heli.severity.cause_mix).
DROP VIEW IF EXISTS mart.v_cause_mix CASCADE;
CREATE VIEW mart.v_cause_mix AS
WITH
grouped AS (
    SELECT
        mission_key,
        is_fatal,
        CASE
            -- fuel exhaustion/starvation ends in a loss of engine power
            WHEN defining_event_key = 'FUEL' THEN 'POWER_LOSS_INCL_FUEL'
            WHEN defining_event_key = 'POWER_LOSS' THEN 'POWER_LOSS_INCL_FUEL'
            -- flight into poor visibility mostly ends as a collision with terrain
            WHEN defining_event_key = 'WEATHER_VISIBILITY' THEN 'TERRAIN_OR_WEATHER'
            WHEN defining_event_key = 'COLLISION_TERRAIN_OBJECT' THEN 'TERRAIN_OR_WEATHER'
            -- 20 external-load events are too few for their own column
            WHEN defining_event_key = 'EXTERNAL_LOAD' THEN 'OTHER_UNKNOWN'
            ELSE defining_event_key
        END AS cause_group
    FROM mart.fact_accident
)

SELECT
    mission_key,
    cause_group,
    COUNT(*) AS accidents,
    COUNT(*) FILTER (WHERE is_fatal) AS fatal_accidents
FROM grouped
GROUP BY mission_key, cause_group;
COMMENT ON VIEW mart.v_cause_mix IS
'Accidents by mission x defining-event group (rare groups merged, D-012), 2008-2024.';
