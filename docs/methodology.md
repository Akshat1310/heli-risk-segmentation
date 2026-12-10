# Methodology

How every number in this repository is produced, in the order the pipeline runs. Each
judgement call that changes a number has an entry (D-001 ... D-020) in
[`decisions.md`](decisions.md) with its reason and cost; this page links to them rather
than repeating them. Published work we compare against is in
[`prior_work.md`](prior_work.md).

## 1. Data

| Source | Role | Snapshot |
|---|---|---|
| NTSB aviation accident database, `avall.zip` (MS Access) | Accidents 2008 onward: events, aircraft, engines, crew, findings, sequence of events, narratives | downloaded 2026-12-03, SHA-256 in [`data/SNAPSHOT.md`](../data/SNAPSHOT.md) |
| NTSB `Pre2008.zip` | 2005-2007 accident **counts and fatal flags only** (older coding regime), for the trend replication | same |
| FAA General Aviation and Part 135 Activity Survey, CY2005-CY2024, Chapter 3 | Flight hours (denominator) by actual use x engine type (rotorcraft piston / turbine), with standard errors; Table 3.3 public-use hours | 19 survey years; there is no 2011 survey |
| FAA Aerospace Forecast FY2013-2033, Table 29 | 2011 rotorcraft-hours estimate (all-mission trend only, flagged, D-003) | transcribed in `reference/faa_hours_2011_forecast.csv` |

Raw files are never committed and never edited. The NTSB file is refreshed monthly, so the
hashes in `data/SNAPSHOT.md` identify the exact version used.

## 2. Scope (what counts as one accident)

- **Unit:** one helicopter in one NTSB accident (`ev_type = ACC`, `acft_category = HELI`).
  Four events in 2008-2024 involve two helicopters and count twice.
- **Kept:** events in the U.S. and its territories; civil aircraft. **Removed:** public-use
  aircraft (federal, state, local, armed forces), foreign air carriers (Part 129),
  unmanned aircraft. This follows the USHST definition.
- **Period:** 2008-2024 for all rates and models. 2024 is the last year with FAA hours; 95%
  of 2024 investigations already have findings (66% for 2025), so it is complete enough.
  2025-2026 accidents sit in `clean.heli_accident_prelim`, counts only, never used.
- **Experimental (amateur-built) helicopters** are excluded from rates (their hours are not
  in the FAA rotorcraft total) and kept in severity models (D-001).
- **Resulting counts:** 2,054 accidents 2008-2024 (severity models); 1,945 without
  experimental; **1,823 in the rate scope** (also without 2011, which has no FAA use split),
  302 of them fatal ([`frequency_results.md`](frequency_results.md)).

## 3. Mission segments (the crosswalk)

`reference/mission_crosswalk.csv` maps NTSB purpose-of-flight codes (plus FAR Part and the
air-medical / sightseeing flags where needed) to 10 segments, each tied to FAA survey use
columns, with a written rationale per row. Rules: no FAA column feeds two segments (a test
enforces it), and the NTSB side follows the FAA questionnaire's own definitions
(`reference/faa_use_definitions.md`). Coverage: 100% of 2008-2024 accidents map to a
segment; every segment has at least 73 rate-scope accidents, so the "merge segments with
fewer than 30 accidents" rule triggered no merges. Judgement calls (air-medical positioning
legs, firefighting, Part 135 without a purpose code) are in D-004, with a sensitivity run
for the largest one.

## 4. Denominator (flight hours)

- FAA survey hours by use x engine type, including public-use flying, because USHST and
  Saleh et al. define the rate that way (D-008). Hours without public use (Table 3.3) are
  shown as a sensitivity for the all-mission rate; they cannot be split by mission.
- Cells FAA suppresses (`*`) are filled by subtraction from published totals, never by
  assumption (D-007).
- Standard errors: FAA relative SEs converted to absolute; pooled hours combine by adding
  variances (independent survey errors assumed).
- 2011: excluded from mission rates; FAA forecast figure used for the all-mission trend,
  with every trend model rerun without it (D-003).

## 5. Pipeline and data quality

`python -m heli all` runs: `download-check` -> `load-raw` -> `build-clean` -> `build-mart`
-> `checks` -> `analysis` -> `export-excel`.

- **PostgreSQL, three schemas.** `raw` = exact copy of the NTSB tables and the parsed FAA
  tables (no edits). `clean` = typed, decoded, filtered (`sql/02_clean`). `mart` = star
  schema with two fact tables sharing dimensions: `fact_accident` (helicopter x event) and
  `fact_exposure` (year x mission x engine), plus views (`sql/03_mart`, `sql/05_views`,
  `sql/06_outputs`).
- **Checks.** `sql/04_checks` (row counts by stage, keys, orphans via anti-joins, code
  validity, nulls, exposure consistency, dates) and `sql/07_output_checks` (the rate card
  and the Power BI facts add up). Any failing check stops the pipeline. Results in
  [`data_quality_report.md`](data_quality_report.md); column meanings in
  [`data_dictionary.md`](data_dictionary.md).
- **Validation gate** before any modelling: annual counts vs USHST (2017: 120 vs 123,
  2018: 123 vs 121, fatal 2018: 24 vs 24, experimental included as USHST does) and rates
  vs USHST and Saleh et al. ([`validation.md`](validation.md)).

## 6. Statistical methods, by question

All random steps use one fixed seed (`HELI_SEED` in `.env.example`). Results docs are
generated by `python -m heli analysis` and reruns are byte-identical.

| Question | Method | Code | Results |
|---|---|---|---|
| Sample size (gate) | Counts by year, mission, mission x 5-year window; rules: >= 30 accidents per segment, ~10 fatal per logistic parameter, no single-year mission rates, chi-square expected cells >= 5 | `phase1.py` | [`sample_size.md`](sample_size.md) |
| Q1 frequency | Rate = accidents / hours x 100,000; **Garwood exact Poisson 95% CI** from chi-square (Gamma) quantiles | `rates.py` | [`frequency_results.md`](frequency_results.md) s1-2 |
| Q5 denominator uncertainty | 10,000 Monte Carlo draws: hours ~ Normal(FAA estimate, FAA SE) truncated at 0; counts from the Gamma(n) / Gamma(n+1) pair behind the Garwood interval, so SE = 0 gives Garwood back (D-011) | `rates.py` | same, "with survey error" columns |
| Q1 rate model | Poisson GLM, then negative-binomial GLM: `accidents ~ mission + engine_type + (year - 2016)`, offset `log(hours)`, unit = year x mission x engine cell (310 cells, 1,782 accidents, D-009). Pearson dispersion, AIC, boundary-corrected LR test for overdispersion, LR test for mission, rate ratios with 95% CI (D-010) | `models.py` | [`frequency_results.md`](frequency_results.md) s5-6 |
| Q2 severity by mission | P(fatal \| accident) with Clopper-Pearson CI; chi-square mission x fatal, Cramer's V; Kendall's tau between frequency and severity ranks | `severity.py` | [`severity_results.md`](severity_results.md) s1 |
| Q3 severity factors | Logistic regression `fatal ~ mission + light + IMC + phase + engine + experimental + log(1 + pilot total hours) + log(1 + hours in type)`; odds ratios + 95% CI, VIF, Hosmer-Lemeshow, decile calibration; missing pilot hours handled two ways (explicit unknown = primary, complete case, D-013); sparse levels merged (D-012); post-crash fire as an extension only | `severity.py` | [`severity_results.md`](severity_results.md) s2 |
| Q3 replication | Air-medical subgroup with Baker et al.'s 3 factors only (35 fatal accidents allow ~3 parameters) | `severity.py` | [`replication.md`](replication.md) s2 |
| Cause mix | Defining event x mission table, chi-square, adjusted standardised residuals, Holm correction; rare groups merged first (D-012) | `severity.py` | [`severity_results.md`](severity_results.md) s4 |
| Q4 trend | Yearly Poisson GLM with offset log(hours), quasi-Poisson SEs when Pearson dispersion > 1 (D-015); interrupted time series (level and slope change after 2016); minimum detectable effect from expected information, confirmed by 2,000 simulated series | `trend.py` | [`trend_results.md`](trend_results.md), [`replication.md`](replication.md) s1 |
| Q5 credibility | Limited fluctuation Z = min(1, sqrt(n / n_full)), n_full = 1,082 (90%, +-5%) and 271 (90%, +-10%); Buhlmann-Straub as a check (D-018); calculator uses own rates (D-016) | `credibility.py` | [`credibility_results.md`](credibility_results.md) s1-5 |
| Frequency x severity | Accident rate x P(fatal), interval from Gamma x Jeffreys Beta draws | `phase4.py` | [`credibility_results.md`](credibility_results.md) s4 |
| Hull / liability proxies | Destroyed helicopters per 100k h (Poisson); fatalities onboard per 100k h with accidents x bootstrap people-per-accident interval (D-017) | `hull_liability.py` | [`credibility_results.md`](credibility_results.md) s6 |

No machine learning is used. Every model is a GLM whose coefficients can be read and
defended.

## 7. Outputs

- `mart.v_mission_rate_card`: one row per mission with every rate, interval, Z and the data
  flag (D-020). The Excel calculator (`python -m heli export-excel`) and the Power BI report
  read it; no business logic sits in the `.pbix` or the workbook beyond multiplication.
- Excel: [`excel/build_guide.md`](../excel/build_guide.md). Power BI:
  [`powerbi/model_spec.md`](../powerbi/model_spec.md),
  [`powerbi/build_guide.md`](../powerbi/build_guide.md).

## 8. Tests and tooling

pytest (`tests/`): rate functions on toy data, Garwood interval against known values,
crosswalk has no duplicate keys and covers every observed code, SQL crosswalk equals the
Python crosswalk, Monte Carlo reproducible with a fixed seed and equal to Garwood when
SE = 0, GLMs on simulated data, the Excel formulas evaluated from the workbook itself.
Linting: ruff (Python), sqlfluff (PostgreSQL dialect). pre-commit runs both and blocks
`.env` and large files.

## 9. Limitations

- **Exposure is a survey estimate.** FAA hours carry sampling error (propagated) and
  possible reporting bias (not measurable here; cf. the Robinson dispute in
  [`prior_work.md`](prior_work.md)).
- **Public-use hours sit inside the mission hours** (D-008), so air medical, aerial
  observation and aerial application rates are likely biased low.
- **No exposure by night, IMC or flight phase** (D-019): those factors are measured as
  severity effects only.
- **Accidents are not claims.** NTSB accidents exclude minor incidents; hull and liability
  proxies are counts, not costs.
- **Associations, not causes.** Odds ratios and rate ratios describe differences between
  groups of accidents or flights.
- **The crosswalk is a judgement call**, documented row by row (D-004).
- **U.S. results may not transfer** to other countries (e.g. India): different fleets,
  rules, terrain and reporting.
