-- Schema for typed, decoded, filtered data. Everything in it is rebuilt from `raw`.
CREATE SCHEMA IF NOT EXISTS clean;
COMMENT ON SCHEMA clean IS
'Typed, decoded and filtered copies of raw data: U.S. civil helicopter accidents and FAA hours.';
