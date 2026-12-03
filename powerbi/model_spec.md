# Power BI data model specification

The report (`powerbi/heli_risk.pbix`) is a thin layer over PostgreSQL. **All business
logic lives in SQL views**: which accidents count, which years have hours, the published
USHST figures, every confidence interval and credibility figure. The .pbix only adds rows
up and divides (`powerbi/measures.dax`). If a number in the report and a number in
`docs/` disagree, the SQL is right and the report has a bug.

## 1. What to import (Import mode, database `heli_risk`)

| Power BI table name (rename to this) | Source in PostgreSQL | Grain | Role |
|---|---|---|---|
| `fact_accident` | `mart.v_pbi_fact_accident` | one helicopter in one accident | fact |
| `fact_exposure` | `mart.v_pbi_fact_exposure` | year x mission x engine type | fact |
| `dim_year` | `mart.v_pbi_dim_year` | year 2008-2024 | dimension |
| `dim_mission` | `mart.dim_mission` | mission (10) | dimension |
| `dim_engine_type` | `mart.dim_engine_type` | piston / turbine / unknown | dimension |
| `dim_phase` | `mart.dim_phase` | phase-of-flight group (9) | dimension |
| `dim_defining_event` | `mart.dim_defining_event` | defining-event group (10) | dimension |
| `dim_condition` | `mart.dim_condition` | light x weather (12) | dimension |
| `rate_card` | `mart.v_mission_rate_card` | mission (10) | precomputed rates + intervals |
| `validation` | `mart.v_validation_ushst` | year (2017, 2018) | validation card |
| `rates_by_mission_year` (optional) | `mart.v_rates_by_mission_year` | mission x year | reconciliation only |

Scope of the facts (decided in SQL, D-001, D-002, D-005): U.S. civil helicopters,
accidents only, public-use and experimental helicopters excluded, 2008-2024. 2011
accidents are in `fact_accident` (counts) but flagged `counts_in_mission_rate = FALSE`,
because the FAA published no hours by use for 2011 (D-003); `fact_exposure` has no 2011 rows.

## 2. Relationships

```
                         dim_year (year)
                        /               \
                1 : *  /                 \  1 : *
                      v                   v
 dim_phase ──1:*──► fact_accident      fact_exposure
 dim_defining_event ─1:*──►  ^   ^         ^   ^
 dim_condition ──1:*──►      |   |         |   |
                        1:*  |   |  1:*    |   | 1:*
                   dim_mission ─────────────   |
                        |        |             |
                    1:1 |   dim_engine_type ───
                        v
                    rate_card            validation (no relationship)
```

| From (one side) | To (many side) | Cardinality | Cross-filter direction |
|---|---|---|---|
| `dim_year[year]` | `fact_accident[year]` | 1 : * | Single (dim filters fact) |
| `dim_year[year]` | `fact_exposure[year]` | 1 : * | Single |
| `dim_mission[mission_key]` | `fact_accident[mission_key]` | 1 : * | Single |
| `dim_mission[mission_key]` | `fact_exposure[mission_key]` | 1 : * | Single |
| `dim_engine_type[engine_type_key]` | `fact_accident[engine_type_key]` | 1 : * | Single |
| `dim_engine_type[engine_type_key]` | `fact_exposure[engine_type_key]` | 1 : * | Single |
| `dim_phase[phase_key]` | `fact_accident[phase_key]` | 1 : * | Single |
| `dim_defining_event[defining_event_key]` | `fact_accident[defining_event_key]` | 1 : * | Single |
| `dim_condition[condition_key]` | `fact_accident[condition_key]` | 1 : * | Single |
| `dim_mission[mission_key]` | `rate_card[mission_key]` | 1 : 1 | Both (Power BI's only choice for 1 : 1) |

`validation` and `rates_by_mission_year` stay unrelated: they are read on their own.

## 3. Why two fact tables share dimensions

An accident **rate** is a ratio of two facts that are recorded at different grains:

* accidents come one row per helicopter per event (`fact_accident`);
* flight hours come as survey totals per year x mission x engine type (`fact_exposure`).

You cannot put hours on the accident rows (most hours have no accident) or accidents on the
hours rows (an accident is not a survey cell). So each fact keeps its own grain, and the
**conformed dimensions** (`dim_year`, `dim_mission`, `dim_engine_type`, the same keys in
both facts) let one slicer filter both at once. When a user picks "Air Med, 2018-2022",
the numerator and the denominator are filtered by the same rows of the same dimensions,
so `Accidents / Hours` stays a like-for-like rate. This is Kimball's "drill across"
pattern.

Phase, defining event and light/weather exist only for accidents (the FAA does not
publish hours by phase of flight or by night/IMC, D-019), so those dimensions relate to
`fact_accident` only. A rate sliced by phase would be meaningless, and the measures return
blank for it (see `measures.dax`, `_Rate Allowed`).

## 4. Rules the report must respect (from the analysis plan)

1. **No single-year rate for a single mission.** The rate measures return BLANK when one
   year and one mission are in context. Use `Rolling 5-yr Rate` for trends.
2. **Rates are shown with intervals.** Bars and points come from `rate_card`, which carries
   the 95% interval; slicers on years or engine type must not change those visuals
   (Edit interactions = None), because the interval belongs to the full period.
3. **Night and IMC are severity-only.** `dim_condition` may slice `Severity %` but never a rate.
4. **Engine type and unknown hours.** 227,600 hours (0.5%) and 14 rate accidents have engine
   type "Unknown / not split"; slicing by engine type leaves them out (D-009).

## 5. Reconciliation numbers (check these after the first refresh)

| Measure, no slicers | Expected | Source of truth |
|---|---|---|
| `Accidents` | 1,945 | `SELECT COUNT(*) FROM mart.v_pbi_fact_accident` |
| `Rate Accidents` | 1,823 | `mart.v_mission_rate_card` (sum of `accidents`) |
| `Rate Fatal Accidents` | 302 | same |
| `Hours` | 48,672,749 | `mart.rate_estimates`, all missions |
| `Accident Rate per 100k` | 3.75 | `docs/frequency_results.md` |
| `Fatal Rate per 100k` | 0.62 | same |
| `Hull-Loss Rate per 100k` | 0.38 | `docs/credibility_results.md` section 5 |
| `Fatalities per 100k` | 1.18 | same |
| `Rolling 5-yr Rate`, Personal, 2024 | 21.23 | `mart.v_rates_by_mission_year` |
| `Rolling 5-yr Rate`, Air Med, 2024 | 1.02 | same |
