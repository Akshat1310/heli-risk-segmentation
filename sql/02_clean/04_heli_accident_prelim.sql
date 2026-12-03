-- 2025 onward: investigations still open and no FAA hours. Counts ONLY - never used in
-- rates, models or conclusions. Kept so the dashboard can show "preliminary" counts.
DROP TABLE IF EXISTS clean.heli_accident_prelim CASCADE;
CREATE TABLE clean.heli_accident_prelim AS
SELECT
    ev_id,
    aircraft_key,
    ev_date,
    ev_year,
    mission_segment,
    is_experimental,
    is_fatal,
    has_findings,
    'PRELIMINARY - investigations open; not used in any rate or model'::TEXT AS status_note
FROM clean.v_heli_scope
WHERE ev_year >= 2025;

ALTER TABLE clean.heli_accident_prelim ADD PRIMARY KEY (ev_id, aircraft_key);
COMMENT ON TABLE clean.heli_accident_prelim IS
'PRELIMINARY 2025+ helicopter accidents: counts only, never used in rates or models.';
