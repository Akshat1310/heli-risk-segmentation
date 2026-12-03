-- Star schema for analysis, Power BI and Excel. Two fact tables at different grains
-- share the same (conformed) dimensions, so accidents and hours can be divided safely.
CREATE SCHEMA IF NOT EXISTS mart;
COMMENT ON SCHEMA mart IS
'Star schema: fact_accident and fact_exposure share dim_year, dim_mission, dim_engine_type.';
