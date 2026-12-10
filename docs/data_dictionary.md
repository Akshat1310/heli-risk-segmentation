# Data dictionary

Generated from the database catalog on 2026-12-04 by `python -m heli checks`. Descriptions come from `COMMENT ON` statements in `sql/`, so they change with the code. Raw NTSB columns are documented by NTSB (`eadmspub.pdf`, https://www.ntsb.gov/Pages/AviationDownloadDataDictionary.aspx).

## Tables and views

| schema | table | kind | description |
|---|---|---|---|
| clean | faa_hours | table | FAA rotorcraft hours (Table 3.2) by year x use category x engine; suppressed engine cells derived by subtraction (D-007). PISTON + TURBINE + UNKNOWN = published category total. |
| clean | faa_hours_annual | table | All-mission FAA rotorcraft hours per survey year, with public-use hours (Table 3.3, D-002). No 2011 row: FAA did not run the survey. |
| clean | heli_accident | table | U.S. civil helicopter accidents 2008-2024, one row per helicopter per event. Used for all rates (in_rate_scope only) and models. |
| clean | heli_accident_2005_2007 | table | 2005-2007 helicopter accidents (Pre2008.mdb): counts and fatal flag for the Q4 replication only. |
| clean | heli_accident_prelim | table | PRELIMINARY 2025+ helicopter accidents: counts only, never used in rates or models. |
| clean | heli_crew | table | Flight crew of helicopters in clean.heli_accident, hours pivoted (placeholders set NULL). |
| clean | heli_findings | table | NTSB findings for helicopters in clean.heli_accident. |
| clean | heli_narrative | table | NTSB probable-cause text for helicopters in clean.heli_accident. |
| clean | heli_public_use_counts | table | Public-use helicopter accidents per year 2005-2024 (counts only; Q4 replication, D-014). |
| clean | heli_scope_base | table | Step A of clean.v_heli_scope: in-scope helicopter accidents, trimmed codes, not decoded. |
| clean | heli_sequence | table | Sequence of events for helicopters in clean.heli_accident, decoded. |
| clean | ref_faa_hours_2011_forecast | table | 2011 rotorcraft hours from FAA Aerospace Forecast FY2013-2033 Table 29 (estimate, no SE). |
| clean | ref_mission_faa_category | table | FAA use category -> mission segment. Primary key on use_category proves no FAA hour is counted in two segments. |
| clean | ref_mission_rule | table | Mission crosswalk rules from reference/mission_crosswalk.csv; '*' matches any value. |
| clean | ref_occurrence | table | NTSB occurrence codes with a defining-event group (reference/occurrence_groups.csv). |
| clean | ref_phase | table | NTSB phase-of-flight codes with an analysis group (reference/phase_groups.csv). |
| clean | v_heli_scope | view | U.S. civil helicopter accidents, all avall years, one row per helicopter per event, decoded. |
| mart | buhlmann_credibility | table | Phase 4b (D-018) Buhlmann-Straub credibility by mission (annual mission rates weighted by hours, 2011 excluded) next to own rates and limited-fluctuation Z/rates. Written by python -m heli analysis. |
| mart | cause_mix_cells | table | Mission x defining-event group: observed, expected, adjusted residual, Holm p. Written by python -m heli analysis. |
| mart | credibility_rates | table | Q5 limited-fluctuation credibility: raw rate, Z, credibility-weighted rate, CI. Written by python -m heli analysis. |
| mart | dim_condition | table | Light condition x basic weather (VMC/IMC). |
| mart | dim_defining_event | table | Defining-event groups (reference/occurrence_groups.csv). |
| mart | dim_engine_type | table | Engine type (shared by both fact tables). |
| mart | dim_mission | table | Mission segments (reference/mission_crosswalk.csv) and the FAA use categories in their hours. |
| mart | dim_phase | table | Phase-of-flight groups (reference/phase_groups.csv). |
| mart | dim_year | table | Calendar years 2005-2026 with usage flags. |
| mart | fact_accident | table | One row per helicopter per accident, 2008-2024. Rates use only in_rate_scope = TRUE. |
| mart | fact_exposure | table | FAA rotorcraft hours by year x mission x engine (no 2011). Includes public-use hours: FAA does not split public use by use category (D-002), so mission rates are biased low. |
| mart | fact_exposure_annual | table | All-mission FAA rotorcraft hours per year, total and excluding public use (D-002). 2011 = Aerospace Forecast estimate (is_survey_year = FALSE, D-003). |
| mart | frequency_severity | table | Expected fatal accidents per 100k hours = accident rate x P(fatal | accident). Written by python -m heli analysis. |
| mart | glm_fit_stats | table | Fit statistics (log-likelihood, AIC, dispersion, NB alpha) of the rate GLMs. Written by python -m heli analysis. |
| mart | glm_rate_ratios | table | Rate ratios (exp(coef)) with 95% CI from the Poisson and negative-binomial rate GLMs on mart.v_glm_cells. Written by python -m heli analysis. |
| mart | hull_liability_rates | table | Phase 4b (D-017) hull-loss rate (helicopters destroyed) and liability proxies (fatalities, fatalities + serious injuries onboard) per 100k hours by mission, 2008-2024 excl. 2011, rate scope. poisson_* = Garwood (naive for people); mc_* = Monte Carlo with FAA hours error (people: accident count x bootstrap people per accident). Written by python -m heli analysis. |
| mart | rate_estimates | table | Phase 3 rates per 100k hours: Garwood exact CI and Monte Carlo CI with FAA survey error (10,000 draws, fixed seed). Written by python -m heli analysis. |
| mart | severity_by_mission | table | P(fatal | accident) by mission 2008-2024 (incl. experimental), exact CI, ranks. Written by python -m heli analysis. |
| mart | severity_model_fit | table | Fit statistics of the Phase 4 logistic models. Written by python -m heli analysis. |
| mart | severity_odds_ratios | table | Odds ratios (95% Wald CI) of every Phase 4 logistic model; hours per doubling. Written by python -m heli analysis. |
| mart | trend_results | table | Q4 trend and ITS rate ratios with 95% CI and minimum detectable effects. Written by python -m heli analysis. |
| mart | v_accident_detail | view | One row per helicopter accident with a 400-character NTSB probable-cause excerpt. |
| mart | v_cause_mix | view | Accidents by mission x defining-event group (rare groups merged, D-012), 2008-2024. |
| mart | v_glm_cells | view | Year x mission x engine cells (accidents, hours) for the rate GLM; rules in decision D-009. |
| mart | v_hull_liability_accidents | view | Rate-scope helicopter accidents (2008-2024 excl. 2011): destroyed flag and people onboard. |
| mart | v_hull_liability_by_mission | view | Hull-loss and people (fatal, fatal + serious) counts and rates per 100k hours by mission. |
| mart | v_mission_rate_card | view | One row per mission: own rates per 100k h with 95% MC intervals (accidents, fatal, hull loss, fatalities), P(fatal), classical Z and credibility benchmark, data flag (D-016/D-020). |
| mart | v_pbi_dim_year | view | Power BI year dimension: 2008-2024; in_mission_rate_years is FALSE for 2011 (no FAA split). |
| mart | v_pbi_fact_accident | view | Power BI accident fact: rate-scope helicopter accidents 2008-2024 with keys, flags, excerpt. |
| mart | v_pbi_fact_exposure | view | Power BI exposure fact: FAA survey hours by year x mission x engine, 2008-2024 excl. 2011. |
| mart | v_prelim_counts | view | PRELIMINARY 2025+ helicopter accident counts by year and mission; never used in rates. |
| mart | v_rates_annual | view | All-mission accidents and rates by year 2008-2024, with and without public-use hours. |
| mart | v_rates_by_mission_window | view | Pooled mission rates per fixed 5-year window and for the full period (2011 excluded). |
| mart | v_rates_by_mission_year | view | Mission x year counts/hours and trailing 5-year rates (no single-year mission rates). |
| mart | v_severity | view | P(fatal | accident) by mission 2008-2024 (incl. experimental) with severity and frequency ranks. |
| mart | v_severity_model | view | Severity-model data: one row per helicopter accident 2008-2024 (incl. experimental), collapsed phases, log pilot hours. Rules in decisions.md D-012. |
| mart | v_trend_annual | view | All-mission accidents and FAA rotorcraft hours by year 2005-2024 for the Q4 trend; 2011 hours are a forecast estimate (is_survey_year = FALSE). |
| mart | v_validation_ushst | view | Validation card: our helicopter accident counts/rates vs USHST published 2017 and 2018. |

## clean.faa_hours

| column | type | description |
|---|---|---|
| year | integer |  |
| use_category | text |  |
| engine_type | text |  |
| hours | double precision |  |
| se_hours | double precision | Standard error in hours (= hours x FAA % SE / 100). |
| var_hours | double precision | Variance (se_hours squared); add variances to combine. |
| hours_source | text |  |

## clean.faa_hours_annual

| column | type | description |
|---|---|---|
| year | integer |  |
| rotorcraft_hours | double precision |  |
| rotorcraft_se_hours | double precision |  |
| rotorcraft_total_derived | boolean |  |
| public_use_hours | double precision |  |
| public_use_se_hours | double precision |  |
| civil_hours_excl_public_use | double precision |  |
| civil_se_hours | double precision |  |

## clean.heli_accident

| column | type | description |
|---|---|---|
| ev_id | text | NTSB event id (one event can involve 2 helicopters). |
| aircraft_key | integer | Aircraft number within the event (1, 2). |
| ntsb_no | text | NTSB case number, e.g. ERA22LA123. |
| regis_no | text |  |
| ev_date | date |  |
| ev_year | integer |  |
| ev_month | integer |  |
| ev_state | text |  |
| is_territory_or_offshore | boolean | TRUE when ev_state is not one of the 50 states + DC (Puerto Rico, Gulf of Mexico, ...). |
| far_part | text |  |
| type_fly | text |  |
| air_medical | text |  |
| site_seeing | text |  |
| med_type_flight | text |  |
| mission_segment | text | Mission segment from reference/mission_crosswalk.csv (first matching rule). |
| crosswalk_rule | integer | rule_order of the crosswalk rule used. |
| acft_make | text |  |
| acft_model | text |  |
| num_eng | integer |  |
| is_experimental | boolean | Amateur-built (NTSB homebuilt = Y). Hours are in FAA Experimental, not Rotorcraft. |
| in_rate_scope | boolean | TRUE = counted in rates (not experimental; decision D-001). |
| engine_type | text | PISTON (reciprocating) / TURBINE (turboshaft etc.) / UNKNOWN. |
| engine_type_source | text | engines table, or make/model lookup when the engine record is missing (decision D-005). |
| ev_highest_injury | text |  |
| is_fatal | boolean | Event highest injury = fatal (USHST convention). |
| is_serious | boolean | Event highest injury = serious (not fatal). |
| damage | text |  |
| is_destroyed | boolean | Aircraft damage = destroyed. |
| fatalities_onboard | bigint | People on board this helicopter who died (injury table). |
| serious_injuries_onboard | bigint |  |
| persons_onboard | bigint |  |
| event_fatalities | integer |  |
| ground_fatalities | integer |  |
| acft_fire | text |  |
| post_crash_fire | boolean | Fire after impact (acft_fire GRD or BOTH); NULL when NTSB recorded unknown. |
| light_cond | text |  |
| light_group | text | DAY / TWILIGHT (dawn, dusk) / NIGHT / UNKNOWN. |
| weather | text | Basic weather: VMC / IMC / UNKNOWN. |
| phase_code | text | Phase of flight of the defining event. |
| phase_group | text | Phase group (reference/phase_groups.csv). |
| defining_event_code | text | Occurrence code of the defining event (Events_Sequence, defining_ev = TRUE). |
| defining_event_group | text | Defining-event group (reference/occurrence_groups.csv). |
| defining_event_text | text |  |
| pic_category | text | Crew category of the pilot in command (crew no. 1): PLT, FLTI, DSTU, KPLT, CPLT. |
| pic_age | integer |  |
| pic_total_hours | double precision | PIC total flight hours, all aircraft (NULL if missing or a placeholder > 60,000). |
| pic_make_model_hours | double precision | PIC hours in this make and model (time in type). |
| pic_rotorcraft_hours | double precision |  |
| n_findings | bigint |  |
| has_findings | boolean | NTSB has recorded findings (investigation substantially complete). |
| n_helicopters_in_event | bigint | Helicopters in scope in the same event (2 = e.g. a mid-air between two helicopters). |

## clean.heli_accident_2005_2007

| column | type | description |
|---|---|---|
| ev_id | text |  |
| aircraft_key | integer |  |
| ev_year | integer |  |
| far_part | text |  |
| type_fly | text |  |
| air_medical | text |  |
| site_seeing | text |  |
| mission_segment | text |  |
| is_experimental | boolean |  |
| in_rate_scope | boolean |  |
| engine_type | text |  |
| is_fatal | boolean |  |

## clean.heli_accident_prelim

| column | type | description |
|---|---|---|
| ev_id | text |  |
| aircraft_key | integer |  |
| ev_date | date |  |
| ev_year | integer |  |
| mission_segment | text |  |
| is_experimental | boolean |  |
| is_fatal | boolean |  |
| has_findings | boolean |  |
| status_note | text |  |

## clean.heli_crew

| column | type | description |
|---|---|---|
| ev_id | text |  |
| aircraft_key | integer |  |
| crew_no | integer |  |
| crew_category | text |  |
| crew_age | integer |  |
| injury_level | text |  |
| is_pic | boolean |  |
| total_hours | double precision |  |
| make_model_hours | double precision |  |
| night_hours | double precision |  |
| last_90_days_hours | double precision |  |

## clean.heli_findings

| column | type | description |
|---|---|---|
| ev_id | text |  |
| aircraft_key | integer |  |
| finding_no | integer |  |
| finding_code | text |  |
| finding_description | text |  |
| category_no | text |  |
| cause_factor | text |  |
| in_probable_cause | text |  |

## clean.heli_narrative

| column | type | description |
|---|---|---|
| ev_id | text |  |
| aircraft_key | integer |  |
| probable_cause | text |  |

## clean.heli_public_use_counts

| column | type | description |
|---|---|---|
| year | integer |  |
| public_use_accidents | bigint |  |
| public_use_fatal | bigint |  |

## clean.heli_scope_base

| column | type | description |
|---|---|---|
| ev_id | text |  |
| aircraft_key | integer |  |
| regis_no | text |  |
| acft_category | text |  |
| far_part | text |  |
| type_fly | text |  |
| air_medical | text |  |
| site_seeing | text |  |
| med_type_flight | text |  |
| homebuilt | text |  |
| damage | text |  |
| acft_fire | text |  |
| acft_make | text |  |
| acft_model | text |  |
| num_eng | integer |  |
| unmanned | boolean |  |
| ntsb_no | text |  |
| ev_date | date |  |
| ev_year | integer |  |
| ev_month | integer |  |
| ev_state | text |  |
| light_cond | text |  |
| wx_cond_basic | text |  |
| ev_highest_injury | text |  |
| inj_tot_f | integer |  |
| inj_f_grnd | integer |  |

## clean.heli_sequence

| column | type | description |
|---|---|---|
| ev_id | text |  |
| aircraft_key | integer |  |
| occurrence_no | integer |  |
| phase_code | text |  |
| phase_group | text |  |
| occurrence_code | text |  |
| event_group | text |  |
| occurrence_description | text |  |
| is_defining_event | boolean |  |

## clean.ref_faa_hours_2011_forecast

| column | type | description |
|---|---|---|
| year | integer |  |
| engine_type | text |  |
| hours | numeric |  |
| source | text |  |
| location | text |  |
| note | text |  |

## clean.ref_mission_faa_category

| column | type | description |
|---|---|---|
| mission_segment | text |  |
| use_category | text |  |

## clean.ref_mission_rule

| column | type | description |
|---|---|---|
| rule_order | integer |  |
| far_part | text |  |
| type_fly | text |  |
| air_medical | text |  |
| site_seeing | text |  |
| mission_segment | text |  |
| faa_use_categories | text |  |
| rationale | text |  |

## clean.ref_occurrence

| column | type | description |
|---|---|---|
| occurrence_code | text |  |
| occurrence_name | text |  |
| event_group | text |  |
| code_source | text |  |
| rationale | text |  |

## clean.ref_phase

| column | type | description |
|---|---|---|
| phase_code | text |  |
| phase_name | text |  |
| phase_group | text |  |
| code_source | text |  |
| rationale | text |  |

## clean.v_heli_scope

| column | type | description |
|---|---|---|
| ev_id | text |  |
| aircraft_key | integer |  |
| ntsb_no | text |  |
| regis_no | text |  |
| ev_date | date |  |
| ev_year | integer |  |
| ev_month | integer |  |
| ev_state | text |  |
| is_territory_or_offshore | boolean |  |
| far_part | text |  |
| type_fly | text |  |
| air_medical | text |  |
| site_seeing | text |  |
| med_type_flight | text |  |
| mission_segment | text |  |
| crosswalk_rule | integer |  |
| acft_make | text |  |
| acft_model | text |  |
| num_eng | integer |  |
| is_experimental | boolean |  |
| in_rate_scope | boolean |  |
| engine_type | text |  |
| engine_type_source | text |  |
| ev_highest_injury | text |  |
| is_fatal | boolean |  |
| is_serious | boolean |  |
| damage | text |  |
| is_destroyed | boolean |  |
| fatalities_onboard | bigint |  |
| serious_injuries_onboard | bigint |  |
| persons_onboard | bigint |  |
| event_fatalities | integer |  |
| ground_fatalities | integer |  |
| acft_fire | text |  |
| post_crash_fire | boolean |  |
| light_cond | text |  |
| light_group | text |  |
| weather | text |  |
| phase_code | text |  |
| phase_group | text |  |
| defining_event_code | text |  |
| defining_event_group | text |  |
| defining_event_text | text |  |
| pic_category | text |  |
| pic_age | integer |  |
| pic_total_hours | double precision |  |
| pic_make_model_hours | double precision |  |
| pic_rotorcraft_hours | double precision |  |
| n_findings | bigint |  |
| has_findings | boolean |  |
| n_helicopters_in_event | bigint |  |

## mart.buhlmann_credibility

| column | type | description |
|---|---|---|
| mission_key | text |  |
| measure | text |  |
| events | bigint |  |
| hours | double precision |  |
| years | bigint |  |
| own_rate_per_100k | double precision |  |
| own_lower | double precision |  |
| own_upper | double precision |  |
| lf_classical_z | double precision |  |
| lf_classical_rate | double precision |  |
| lf_looser_z | double precision |  |
| lf_looser_rate | double precision |  |
| buhlmann_z | double precision |  |
| buhlmann_rate_per_100k | double precision |  |
| buhlmann_lower | double precision |  |
| buhlmann_upper | double precision |  |
| buhlmann_z_if_vhm_tenth | double precision |  |
| collective_mean_per_100k | double precision |  |
| epv | double precision |  |
| vhm | double precision |  |
| k_hours | double precision |  |
| vhm_negative | boolean |  |
| period | text |  |

## mart.cause_mix_cells

| column | type | description |
|---|---|---|
| mission_key | text |  |
| cause_group | text |  |
| observed | bigint |  |
| expected | double precision |  |
| adjusted_residual | double precision |  |
| p_holm | double precision |  |

## mart.credibility_rates

| column | type | description |
|---|---|---|
| mission_key | text |  |
| measure | text |  |
| standard | text |  |
| is_primary_standard | boolean |  |
| n_full | double precision |  |
| events | bigint |  |
| hours | double precision |  |
| raw_rate_per_100k | double precision |  |
| raw_lower | double precision |  |
| raw_upper | double precision |  |
| z | double precision |  |
| portfolio_rate_per_100k | double precision |  |
| credibility_rate_per_100k | double precision |  |
| credibility_lower | double precision |  |
| credibility_upper | double precision |  |
| period | text |  |

## mart.dim_condition

| column | type | description |
|---|---|---|
| condition_key | text |  |
| light_group | text |  |
| weather | text |  |
| sort_order | integer |  |

## mart.dim_defining_event

| column | type | description |
|---|---|---|
| defining_event_key | text |  |
| defining_event_name | text |  |
| member_codes | text |  |

## mart.dim_engine_type

| column | type | description |
|---|---|---|
| engine_type_key | text |  |
| engine_type_name | text |  |
| note | text |  |

## mart.dim_mission

| column | type | description |
|---|---|---|
| mission_key | text |  |
| mission_name | text |  |
| faa_use_categories | text |  |
| sort_order | bigint |  |

## mart.dim_phase

| column | type | description |
|---|---|---|
| phase_key | text |  |
| phase_name | text |  |
| member_codes | text |  |

## mart.dim_year

| column | type | description |
|---|---|---|
| year | integer |  |
| has_faa_use_split | boolean |  |
| in_study_period | boolean |  |
| in_mission_rate_years | boolean |  |
| is_preliminary | boolean |  |
| is_replication_only | boolean |  |
| window_5yr | text |  |
| is_post_ushst_2016 | boolean |  |
| year_centred_2016 | integer |  |

## mart.fact_accident

| column | type | description |
|---|---|---|
| ev_id | text |  |
| aircraft_key | integer |  |
| ntsb_no | text |  |
| ev_date | date |  |
| year | integer |  |
| mission_key | text |  |
| engine_type_key | text |  |
| phase_key | text |  |
| defining_event_key | text |  |
| condition_key | text |  |
| in_rate_scope | boolean | TRUE = counts in rates (experimental helicopters excluded, D-001). |
| is_experimental | boolean |  |
| is_fatal | boolean |  |
| is_serious | boolean |  |
| is_destroyed | boolean |  |
| fatalities_onboard | bigint |  |
| serious_injuries_onboard | bigint |  |
| post_crash_fire | boolean |  |
| pic_category | text |  |
| pic_total_hours | double precision |  |
| pic_make_model_hours | double precision |  |
| far_part | text |  |
| acft_make | text |  |
| acft_model | text |  |
| is_territory_or_offshore | boolean |  |
| n_helicopters_in_event | bigint |  |
| has_findings | boolean |  |

## mart.fact_exposure

| column | type | description |
|---|---|---|
| year | integer |  |
| mission_key | text |  |
| engine_type_key | text |  |
| hours | double precision |  |
| var_hours | double precision | Sampling variance of hours; sum it across rows, then take SQRT for the standard error. |
| se_hours | double precision |  |
| includes_derived_cells | boolean |  |
| hours_source | text |  |

## mart.fact_exposure_annual

| column | type | description |
|---|---|---|
| year | integer |  |
| rotorcraft_hours | double precision |  |
| rotorcraft_se_hours | double precision |  |
| public_use_hours | double precision |  |
| public_use_se_hours | double precision |  |
| civil_hours_excl_public_use | double precision |  |
| civil_se_hours | double precision |  |
| public_use_pct | numeric |  |
| is_survey_year | boolean | TRUE = FAA survey measurement with SE; FALSE = 2011 forecast estimate (trend work only). |
| hours_note | text |  |

## mart.frequency_severity

| column | type | description |
|---|---|---|
| mission_key | text |  |
| accidents | bigint |  |
| fatal_accidents | bigint |  |
| hours | double precision |  |
| accident_rate_per_100k | double precision |  |
| accident_rate_lower | double precision |  |
| accident_rate_upper | double precision |  |
| pct_fatal | double precision |  |
| pct_fatal_lower | double precision |  |
| pct_fatal_upper | double precision |  |
| expected_fatal_per_100k | double precision |  |
| expected_fatal_lower | double precision |  |
| expected_fatal_upper | double precision |  |
| period | text |  |

## mart.glm_fit_stats

| column | type | description |
|---|---|---|
| model | text |  |
| parameters | bigint |  |
| log_likelihood | double precision |  |
| aic | double precision |  |
| pearson_dispersion | double precision |  |
| nb_alpha | double precision |  |

## mart.glm_rate_ratios

| column | type | description |
|---|---|---|
| model | text |  |
| factor | text |  |
| level | text |  |
| reference | text |  |
| rate_ratio | double precision |  |
| rr_lower | double precision |  |
| rr_upper | double precision |  |
| p_value | double precision |  |
| coef | double precision |  |
| se | double precision |  |

## mart.hull_liability_rates

| column | type | description |
|---|---|---|
| mission_key | text |  |
| measure | text |  |
| measure_label | text |  |
| accidents | bigint |  |
| events | bigint |  |
| per_accident | double precision |  |
| max_per_accident | bigint |  |
| accidents_with_event | bigint |  |
| hours | double precision |  |
| se_hours | double precision |  |
| rate_per_100k | double precision |  |
| poisson_lower | double precision |  |
| poisson_upper | double precision |  |
| mc_lower | double precision |  |
| mc_upper | double precision |  |
| damage_unknown | bigint |  |
| interval_method | text |  |
| period | text |  |
| rank | bigint |  |

## mart.rate_estimates

| column | type | description |
|---|---|---|
| scope | text |  |
| variant | text |  |
| period | text |  |
| mission_key | text |  |
| engine_type_key | text |  |
| measure | text |  |
| events | bigint |  |
| hours | double precision |  |
| se_hours | double precision |  |
| se_pct | double precision |  |
| rate_per_100k | double precision |  |
| garwood_lower | double precision |  |
| garwood_upper | double precision |  |
| mc_lower | double precision |  |
| mc_upper | double precision |  |
| mc_widening_pct | double precision |  |

## mart.severity_by_mission

| column | type | description |
|---|---|---|
| mission_key | text |  |
| accidents | bigint |  |
| fatal | bigint |  |
| pct_fatal | double precision |  |
| pct_lower | double precision |  |
| pct_upper | double precision |  |
| accident_rate_per_100k | double precision |  |
| severity_rank | bigint |  |
| frequency_rank | bigint |  |

## mart.severity_model_fit

| column | type | description |
|---|---|---|
| model | text |  |
| rows | bigint |  |
| fatal | bigint |  |
| parameters | bigint |  |
| events_per_parameter | double precision |  |
| aic | double precision |  |
| hosmer_lemeshow_p | double precision |  |
| max_vif | double precision |  |

## mart.severity_odds_ratios

| column | type | description |
|---|---|---|
| model | text |  |
| factor | text |  |
| level | text |  |
| reference | text |  |
| odds_ratio | double precision |  |
| or_lower | double precision |  |
| or_upper | double precision |  |
| p_value | double precision |  |
| coef | double precision |  |
| se | double precision |  |

## mart.trend_results

| column | type | description |
|---|---|---|
| analysis | text |  |
| years | text |  |
| outcome | text |  |
| term | text |  |
| rate_ratio | double precision |  |
| rr_lower | double precision |  |
| rr_upper | double precision |  |
| p_value | double precision |  |
| mde_decrease_rr | double precision |  |
| mde_increase_rr | double precision |  |
| model | text |  |
| dispersion | double precision |  |
| joint_test_p | double precision |  |

## mart.v_accident_detail

| column | type | description |
|---|---|---|
| ev_id | text |  |
| aircraft_key | integer |  |
| ntsb_no | text |  |
| ev_date | date |  |
| year | integer |  |
| mission_key | text |  |
| engine_type_key | text |  |
| phase_key | text |  |
| defining_event_key | text |  |
| condition_key | text |  |
| is_fatal | boolean |  |
| fatalities_onboard | bigint |  |
| acft_make | text |  |
| acft_model | text |  |
| probable_cause_excerpt | text |  |

## mart.v_cause_mix

| column | type | description |
|---|---|---|
| mission_key | text |  |
| cause_group | text |  |
| accidents | bigint |  |
| fatal_accidents | bigint |  |

## mart.v_glm_cells

| column | type | description |
|---|---|---|
| year | integer |  |
| year_centred_2016 | integer |  |
| mission_key | text |  |
| engine_type_key | text |  |
| hours | double precision |  |
| var_hours | double precision |  |
| accidents | bigint |  |
| fatal_accidents | bigint |  |

## mart.v_hull_liability_accidents

| column | type | description |
|---|---|---|
| ev_id | text |  |
| aircraft_key | integer |  |
| year | integer |  |
| mission_key | text |  |
| is_destroyed | boolean |  |
| damage_unknown | boolean |  |
| fatalities_onboard | bigint |  |
| serious_injuries_onboard | bigint |  |
| fatal_or_serious_onboard | bigint |  |

## mart.v_hull_liability_by_mission

| column | type | description |
|---|---|---|
| mission_key | text |  |
| accidents | bigint |  |
| rate_view_accidents | numeric |  |
| destroyed | bigint |  |
| damage_unknown | bigint |  |
| accidents_with_fatality | bigint |  |
| fatalities | numeric |  |
| serious_injuries | numeric |  |
| fatal_or_serious | numeric |  |
| max_fatal_or_serious_per_accident | bigint |  |
| hours | double precision |  |
| se_hours | double precision |  |
| hull_loss_rate_per_100k | double precision |  |
| fatalities_per_100k | double precision |  |
| fatal_or_serious_per_100k | double precision |  |

## mart.v_mission_rate_card

| column | type | description |
|---|---|---|
| sort_order | bigint |  |
| mission_key | text |  |
| mission_name | text |  |
| period | text |  |
| accidents | bigint |  |
| fatal_accidents | bigint |  |
| destroyed | bigint |  |
| fatalities | bigint |  |
| hours | double precision |  |
| hours_se_pct | double precision |  |
| accident_rate | double precision |  |
| accident_lower | double precision |  |
| accident_upper | double precision |  |
| accident_garwood_lower | double precision |  |
| accident_garwood_upper | double precision |  |
| fatal_rate | double precision |  |
| fatal_lower | double precision |  |
| fatal_upper | double precision |  |
| hull_loss_rate | double precision |  |
| hull_loss_lower | double precision |  |
| hull_loss_upper | double precision |  |
| fatalities_rate | double precision |  |
| fatalities_lower | double precision |  |
| fatalities_upper | double precision |  |
| share_fatal | double precision |  |
| share_fatal_lower | double precision |  |
| share_fatal_upper | double precision |  |
| z_classical_accidents | double precision |  |
| z_classical_fatal | double precision |  |
| benchmark_accident_rate | double precision |  |
| benchmark_fatal_rate | double precision |  |
| data_flag | text |  |
| portfolio_accident_rate | double precision |  |
| portfolio_fatal_rate | double precision |  |
| accident_rate_vs_portfolio | double precision |  |
| accident_rate_rank | bigint |  |
| fatal_rate_rank | bigint |  |

## mart.v_pbi_dim_year

| column | type | description |
|---|---|---|
| year | integer |  |
| window_5yr | text |  |
| in_mission_rate_years | boolean |  |
| is_post_ushst_2016 | boolean |  |
| year_label | text |  |

## mart.v_pbi_fact_accident

| column | type | description |
|---|---|---|
| ev_id | text |  |
| aircraft_key | integer |  |
| ntsb_no | text |  |
| ev_date | date |  |
| year | integer |  |
| mission_key | text |  |
| engine_type_key | text |  |
| phase_key | text |  |
| defining_event_key | text |  |
| condition_key | text |  |
| is_fatal | boolean |  |
| is_serious | boolean |  |
| is_destroyed | boolean |  |
| fatalities_onboard | bigint |  |
| serious_injuries_onboard | bigint |  |
| counts_in_mission_rate | boolean |  |
| acft_make | text |  |
| acft_model | text |  |
| probable_cause_excerpt | text |  |

## mart.v_pbi_fact_exposure

| column | type | description |
|---|---|---|
| year | integer |  |
| mission_key | text |  |
| engine_type_key | text |  |
| hours | double precision |  |
| var_hours | double precision |  |
| includes_derived_cells | boolean |  |

## mart.v_prelim_counts

| column | type | description |
|---|---|---|
| year | integer |  |
| mission_key | text |  |
| accidents | bigint |  |
| fatal_accidents | bigint |  |
| with_findings | bigint |  |

## mart.v_rates_annual

| column | type | description |
|---|---|---|
| year | integer |  |
| accidents_incl_experimental | bigint |  |
| fatal_incl_experimental | bigint |  |
| accidents | bigint |  |
| fatal_accidents | bigint |  |
| rotorcraft_hours | double precision |  |
| civil_hours_excl_public_use | double precision |  |
| public_use_pct | numeric |  |
| accident_rate_per_100k | double precision |  |
| fatal_rate_per_100k | double precision |  |
| accident_rate_excl_public_use | double precision |  |
| fatal_rate_excl_public_use | double precision |  |
| accidents_change_vs_prior_year | bigint |  |
| is_survey_year | boolean |  |
| hours_note | text |  |

## mart.v_rates_by_mission_window

| column | type | description |
|---|---|---|
| period | text |  |
| mission_key | text |  |
| accidents | numeric |  |
| fatal_accidents | numeric |  |
| hours | double precision |  |
| se_hours | double precision |  |
| accident_rate_per_100k | double precision |  |
| fatal_rate_per_100k | double precision |  |

## mart.v_rates_by_mission_year

| column | type | description |
|---|---|---|
| year | integer |  |
| mission_key | text |  |
| accidents | bigint |  |
| fatal_accidents | bigint |  |
| hours | double precision |  |
| var_hours | double precision |  |
| se_hours | double precision |  |
| accidents_5yr | numeric |  |
| fatal_5yr | numeric |  |
| hours_5yr | double precision |  |
| se_hours_5yr | double precision |  |
| years_with_hours_5yr | bigint |  |
| accident_rate_5yr_per_100k | double precision |  |
| fatal_rate_5yr_per_100k | double precision |  |

## mart.v_severity

| column | type | description |
|---|---|---|
| mission_key | text |  |
| accidents | bigint |  |
| fatal_accidents | bigint |  |
| destroyed | bigint |  |
| fatalities_onboard | numeric |  |
| pct_fatal | numeric |  |
| accident_rate_per_100k | double precision |  |
| severity_rank | bigint |  |
| frequency_rank | bigint |  |

## mart.v_severity_model

| column | type | description |
|---|---|---|
| ev_id | text |  |
| aircraft_key | integer |  |
| year | integer |  |
| mission_key | text |  |
| engine_type_key | text |  |
| fatal | integer |  |
| experimental | integer |  |
| in_rate_scope | boolean |  |
| light_group | text |  |
| weather | text |  |
| night | integer |  |
| imc | integer |  |
| post_crash_fire | boolean |  |
| phase_model | text |  |
| pic_total_hours | double precision |  |
| pic_make_model_hours | double precision |  |
| log_pic_total | double precision |  |
| log_pic_in_type | double precision |  |
| has_unknown_condition | boolean |  |

## mart.v_trend_annual

| column | type | description |
|---|---|---|
| year | integer |  |
| accidents | bigint |  |
| fatal_accidents | bigint |  |
| accidents_incl_experimental | bigint |  |
| fatal_incl_experimental | bigint |  |
| accidents_incl_public_use | bigint |  |
| fatal_incl_public_use | bigint |  |
| hours | double precision |  |
| se_hours | double precision |  |
| is_survey_year | boolean |  |
| year_centred_2016 | integer |  |
| post_2016 | integer |  |
| years_after_2016 | integer |  |
| accident_rate_per_100k | double precision |  |
| fatal_rate_per_100k | double precision |  |

## mart.v_validation_ushst

| column | type | description |
|---|---|---|
| year | integer |  |
| ushst_accidents | integer |  |
| our_accidents | bigint |  |
| accidents_gap_pct | numeric |  |
| ushst_accident_rate | numeric |  |
| our_accident_rate | double precision |  |
| faa_survey_hours | double precision |  |
| hours_implied_by_ushst | numeric |  |
