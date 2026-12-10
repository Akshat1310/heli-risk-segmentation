# CLAUDE.md — U.S. Helicopter Operations Risk Segmentation

> **Session start:** read `docs/PROGRESS.md` first (a local-only working log, not in the public repo): it holds the current phase, what is waiting on whom, and decisions already made. Update it at the end of each work session. Every judgement call that changes a number is recorded, with its reason, in `docs/decisions.md`.

You are helping me build my flagship Data Analyst portfolio project. Read this whole file before doing anything. It is the single source of truth for scope, standards and how we work together. If anything here conflicts with what you think is best, tell me and ask — do not silently change scope.

---

## 1. Who I am and how to work with me

- I am a fresher (BTech CSE, AI/ML) moving into data analytics. I know Python/pandas well, SQL only at a basic level, and I am new to PostgreSQL, Power BI and Excel modelling.
- **Do not lower the standard of the project because I am a beginner.** Build it to the standard of a professional analytics engagement. Instead, **explain everything to me in simple terms** as you go: what you did, why, and what an interviewer might ask about it.
- I will be interviewed on this project. I must be able to defend every number and every design choice. So:
  - After each phase, write `docs/learning/phase-N.md`: plain-language explanation of what was built, key concepts (e.g. "what is an offset in a Poisson model"), and 5–10 likely interview questions with short model answers.
  - Prefer clear, readable code with comments over clever code.
- Environment: **Windows 11, VS Code, PowerShell**, Claude Code. WSL can be enabled if needed (I agreed). I have 16 GB RAM.

### Things you must ask me to do (never assume, never work around)

Stop and ask me, with exact step-by-step instructions, whenever a step needs any of these:

- Installing software (PostgreSQL, Power BI Desktop, Microsoft Access Database Engine, WSL, Git, Python versions) or anything needing admin rights.
- Creating accounts, signing in, entering passwords, or creating a GitHub repository / authenticating `gh` or `git push`.
- Downloading a file that the website blocks for scripts, or anything behind a sign-in.
- Purchasing anything (e.g. Microsoft 365 for desktop Excel).
- Any GUI work you cannot do yourself (e.g. connecting Power BI Desktop to the database, saving and exporting the report).
- Pushing to GitHub (always ask before `git push`).
- Deleting files outside the repo, or any destructive database command (`DROP DATABASE`, etc.).

Never put passwords, connection strings or API keys in code or commits. Use a `.env` file (gitignored) plus a committed `.env.example`.

---

## 2. The business problem

**Stakeholder:** an aviation insurer's underwriting team (primary) pricing hull and liability cover for U.S. civil helicopter operators. Secondary: an operator's safety manager.

**Decision:** how much premium rates should differ by mission segment (air medical, air tour, aerial application, external load, instruction, personal, etc.), which risk factors to ask about on applications (night ops, IMC, pilot experience), and where segment data is too thin to price on its own.

**What already exists (do not claim these as our discoveries):**
- U.S. Helicopter Safety Team (USHST) publishes 5-year fatal accident rates per 100,000 hours by 14 CFR Part. Dec 2025 report, CY2021–2025: Part 91 = 0.58, Part 133 = 0.58, Part 135 = 0.38, Part 137 = 1.4. Their definition: U.S.-registered, operating in U.S./territories (incl. offshore), not public aircraft. Source: https://www.faasafety.gov/spans/noticeView.aspx?nid=14771
- USHST preliminary annual figures: 2017 accident rate 3.55 per 100k hrs (fatal 0.59), 123 accidents; 2018 accident rate 3.62, 121 accidents, 24 fatal accidents.
- LA Times (2018) computed fatal rates by helicopter model 2006–2016; Robinson disputed FAA flight-hour estimates. Notebook: https://nbviewer.jupyter.org/github/datadesk/helicopter-accident-analysis/tree/master/notebook.ipynb
- Vertical Aviation International / USHST rotorcraft dashboards show accident **counts and shares** by industry sector (personal, air ambulance, air tour, aerial application, etc.) — not exposure-adjusted rates by sector as far as we found.
- Saleh et al. (Georgia Tech), PLOS One 2019, "Maintenance and inspection as risk factors in helicopter accidents" (https://doi.org/10.1371/journal.pone.0211424): using 2005–2015 data, U.S. civil helicopter fatal accident rate averaged ~0.7 per 100k flight-hours since 2005 with **no statistically significant improvement**; total accident rate ~4.8 per 100k. The same group published a logistic-regression study of helicopter configuration and accidents (PLOS One 2020, "Statistical learning for turboshaft helicopter accidents using logistic regression").
- Baker et al., "EMS Helicopter Crashes: What Influences Fatal Outcome?" (NTSB records 1983–2005, 182 crashes, 39% fatal): logistic regression; post-crash fire OR 16.1 (95% CI 5.0–51.5), plus weather/darkness factors. https://stacks.cdc.gov/view/cdc/191782
- FAA report DOT/FAA/AM-21/19, "Medical Helicopter Accident Review" (EMS vs non-EMS rates 1999–2017, logistic regression; visibility/darkness and pilot decision-making as fatality factors). https://libraryonline.erau.edu/online-full-text/faa-aviation-medicine-reports/AM21-19.pdf
- Later HEMS fatality studies exist (Bayesian logistic 2005–2018; XGBoost 2025). We deliberately do NOT use ML.

Write a short **"Prior work"** section in the README summarising these, and position Q3 and Q4 as **replicate-and-extend**, not as new findings.

**Our contribution (state exactly this, no more):**
1. Segmentation by **mission**, not only by regulatory Part.
2. **Frequency and severity modelled separately**, as insurers price them.
3. **Uncertainty in the denominator propagated** (FAA hours are survey estimates with standard errors).
4. A **decision artefact**: credibility-weighted rate table + Excel underwriting calculator + decision memo.

We do not claim new safety discoveries.

---

## 3. Business questions and hypotheses

| # | Question | Hypothesis | Method |
|---|---|---|---|
| Q1 | Which missions have the highest accident frequency per 100k hours? | Rates differ across missions (H0: equal) | Poisson vs negative-binomial GLM, offset log(hours), likelihood-ratio test |
| Q2 | Does severity rank segments differently from frequency? | Some low-frequency segments have high P(fatal \| accident) | Chi-square + logistic regression |
| Q3 | Which conditions raise severity given an accident? (replicate-and-extend Baker et al. / FAA AM-21/19 on 2008–2024 data, and extend from air ambulance to all missions) | Night, IMC, low pilot time-in-type, certain phases (and post-crash fire, if a usable field exists) raise P(fatal) | Multivariable logistic regression, odds ratios + 95% CI; compare our ORs with the published ones |
| Q4 | Has the "no significant improvement" finding (Saleh et al., 2005–2015) held through 2024, especially after USHST's 2016 push? | Step 1: reproduce ~0.7 fatal and ~4.8 total per 100k for 2005–2015. Step 2: test for a post-2016 change on 2005–2024 | Poisson/NB trend GLM with hours offset; interrupted time series; report power honestly |
| Q5 | How certain is each segment rate? | Some segments are too small to price alone | Poisson + survey Monte Carlo intervals; limited-fluctuation credibility |

Q2 and Q3 need no flight hours — they survive even if the mission crosswalk is weak.

---

## 4. Data sources

| Source | Use | Notes |
|---|---|---|
| NTSB `avall.zip` — https://data.ntsb.gov/avdata/ | Accidents (numerator) | MS Access MDB, ~96 MB zip, refreshed monthly, covers 2008→present (refreshed monthly; snapshot seen dated Aug 2026). NTSB moves bulk downloads to an API on 5 April 2027 — download now and freeze a snapshot. |
| NTSB `Pre2008.zip` — same page | 2005–2007 accident **counts and fatal flags only**, for the Q4 replication | Older coding regime: do NOT use its findings/cause codes; use it only for counts, injury severity, aircraft category, purpose of flight. |
| NTSB docs — `eadmspub.pdf`, `codman.pdf` on the same page; online dictionary https://www.ntsb.gov/Pages/AviationDownloadDataDictionary.aspx | Schema, code tables | Code tables are also inside the MDB. |
| FAA General Aviation and Part 135 Activity Survey — https://www.faa.gov/data_research/aviation_data_statistics/general_aviation/cy2024 (and the CY pages for earlier years) | Flight hours (denominator) by aircraft type × actual use, with standard errors | Chapter 3 tables give hours by actual use by aircraft type (rotorcraft piston/turbine). **No 2011 estimates exist** — FAA says to use its Aerospace Forecast estimates for 2011; use that for the rotorcraft total, flag it, and run a sensitivity check excluding 2011. Use-category splits for 2011 are not available: exclude 2011 from mission-level rates. **Latest published year is CY2024** (the CY2025 survey was still being collected in 2026). Table numbering may differ by year — verify each year. Rotorcraft are 100% sampled in recent surveys. |
| FAA Aircraft Registry (releasable database) | Optional: fleet by make/model | Verify availability before relying on it. |

NTSB table relationships: `events` (key `ev_id`) → `aircraft`, `dt_events`, `NTSB_Admin` (FK `ev_id`) → `engines`, `Events_Sequence`, `Findings`, `Flight_Crew`, `injury`, `narratives` (FK `ev_id` + `Aircraft_Key`). `Occurrences` and `seq_of_events` are empty. Verify all of this against the actual file — do not trust this summary blindly.

**Rules for data:**
- Raw data lives in `data/raw/` and is **never committed** (gitignored). Record download date, source URL, file size and SHA-256 in `data/SNAPSHOT.md`.
- Never fabricate, simulate or "fill in" data. If something is missing, report it and ask me.
- If a site blocks scripted download, give me the exact URL and folder to save it into.

---

## 5. Architecture

```
NTSB MDB ─┐
FAA tables ├─► Python ingest ─► PostgreSQL: raw ─► clean ─► mart ─┬─► Python stats notebooks
Crosswalk ─┘                                                       ├─► Power BI (reads mart views)
                                                                   └─► Excel underwriting calculator
```

### PostgreSQL (local, version 16+), database `heli_risk`, three schemas
- `raw`: exact copy of every NTSB table needed + `raw.faa_hours_by_use` (year, aircraft_type, use_category, hours, std_error_pct, source_table). No edits.
- `clean`: typed, decoded, filtered: U.S.-registered civil helicopters (`acft_category` = helicopter), accidents (not incidents), 2008 → 2024 for all rate work (2024 is the last year with FAA hours; also check investigation completeness for 2023–2024 and justify). 2025–2026 accidents go in a separate `clean.heli_accident_prelim` table: counts only, clearly labelled preliminary, never used in rates, models or conclusions. A separate `clean.heli_accident_2005_2007` (from Pre2008) feeds only the Q4 replication. Also exclude public-use aircraft and keep only U.S./territories. Tables: `heli_accident` (one row per helicopter per event), `heli_crew`, `heli_findings`, `heli_sequence`.
- `mart`: star schema with **two fact tables sharing conformed dimensions**:
  - `fact_accident` (grain: helicopter × event): flags fatal / serious / destroyed, counts of fatalities, keys to dims.
  - `fact_exposure` (grain: year × mission × engine type): hours, std_error.
  - Dims: `dim_year`, `dim_mission`, `dim_engine_type`, `dim_phase`, `dim_defining_event`, `dim_condition` (light, weather).
  - Views for Power BI: `mart.v_rates_by_mission_year`, `mart.v_severity`, etc. **No business logic inside the .pbix** — it lives in SQL views.

### Mission crosswalk — the most important file
`reference/mission_crosswalk.csv`: maps NTSB flight-purpose codes (and FAR Part where needed) to FAA survey use categories, with a `rationale` column for every row. Hand-reviewed by me. Report the **share of accidents that end up "unmapped"**; target < 10%. If coverage is poor, merge into 6–8 broad segments and tell me.

### SQL standards (I want to show strong SQL)
- Numbered files under `sql/01_raw`, `02_clean`, `03_mart`, `04_checks`, `05_views`. Each file idempotent (`CREATE OR REPLACE`, `DROP ... IF EXISTS` inside our schemas only).
- Use CTEs (one named step per transformation), multi-key joins, anti-joins for orphan checks, window functions (`SUM() OVER (PARTITION BY ... ORDER BY year ROWS BETWEEN 4 PRECEDING AND CURRENT ROW)`, `RANK()`, `LAG()`), `generate_series` where useful.
- `sql/04_checks`: data-quality assertions (row counts by stage, null shares of key columns, invalid codes, duplicate keys, orphans). A check that fails must stop the pipeline.
- Lint with `sqlfluff` (postgres dialect).

### Python
- Python 3.11+ in `.venv`. Packages pinned in `requirements.txt`: pandas, numpy, scipy, statsmodels, sqlalchemy, psycopg[binary], python-dotenv, pyodbc (if ACE route), openpyxl, matplotlib, seaborn (optional), jupyter, pytest, ruff, sqlfluff.
- Code in `src/heli/` (ingest, crosswalk, rates, models, export). Notebooks call functions from `src/` — no 300-line notebook cells.
- **Windows has no `make` by default.** Provide a CLI: `python -m heli <step>` with steps `download-check`, `load-raw`, `build-clean`, `build-mart`, `checks`, `analysis`, `export-excel`, `all`.
- Reading the MDB on Windows: try **Microsoft Access Database Engine (ACE) driver + pyodbc** first (bitness must match Python — check and tell me which installer I need). Fallback: **WSL + `mdbtools`** (`mdb-tables`, `mdb-export`). Ask me to install whichever is needed.
- Tests in `tests/` (pytest): rate function correctness on toy data, exact Poisson CI against known values, crosswalk has no duplicate keys and covers all observed codes, Monte Carlo is reproducible with a fixed seed.
- Lint/format with `ruff`. Set up `pre-commit` (ruff, sqlfluff, no large files, no `.env`).

---

## 6. Analysis specification

Use a fixed random seed everywhere. Every number that appears in the README or memo must be produced by code in the repo and traceable to a query or function.

0. **Sample-size check (gate, before any modelling)** → `docs/sample_size.md`: accidents, fatal accidents and hours by year, by mission, and by mission × 5-year window; air-ambulance counts separately. Apply and document these rules:
   - Mission segments with < 30 accidents in 2008–2024 are merged into a neighbouring segment or "other" (state which).
   - Logistic models: at least ~10 fatal accidents per estimated parameter; drop or collapse predictors to meet this.
   - Never report a single-year rate for a single mission; use pooled 5-year windows or the full period.
   - Chi-square tables: collapse cells until expected counts are ≥ 5.
   Report the expected numbers to me (rough prior expectation: ~120–165 helicopter accidents/year, ~20–25 fatal/year, so ~2,000+ accidents and ~350+ fatal over 2008–2024 — confirm from the data, do not assume).
1. **Data-quality audit** → `docs/data_quality_report.md`: row counts per stage, nulls in key fields, code validity vs code tables, duplicates, multi-aircraft events, investigation-lag check (share of events in recent years still lacking findings/probable cause — use this to justify the end year).
2. **Validation against published figures** (make-or-break): reproduce USHST-style numbers as closely as definitions allow — annual helicopter accident counts (e.g. 2017 ≈ 123, 2018 ≈ 121) and rates per 100k hours, and 5-year fatal rates by Part for CY2021–2025 if exposure by Part can be approximated from survey use categories (state the approximation). Explain every gap > ~10% in `docs/validation.md`. **Gate: stop and report to me before Phase 3.**
3. **Frequency by mission**: rate = accidents / hours × 100,000 per mission and per 5-year window; **exact (Garwood) Poisson 95% CIs** via chi-square quantiles.
4. **Denominator uncertainty**: 10,000 Monte Carlo draws — hours ~ Normal(estimate, SE) truncated at > 0, counts ~ Poisson(observed) (or Gamma posterior) — report the widened interval next to the Poisson-only interval.
5. **Rate model**: Poisson GLM then negative-binomial GLM, `accidents ~ mission + engine_type + year (centred)`, `offset = log(hours)`. Report dispersion statistic, AIC comparison, rate ratios with 95% CIs, likelihood-ratio test for mission. If mission × engine hours are not jointly published, do not cross them — model separately and say so.
6. **Severity model**: logistic regression `fatal ~ mission + light_condition + weather (VMC/IMC) + phase_of_flight + log(pilot_total_hours) + log(pilot_time_in_type) + engine_type`. Report odds ratios + 95% CI, VIF, calibration (decile plot), and missing-data handling shown **two ways** (complete-case vs explicit "unknown" level). Keep categories with enough events; collapse sparse levels and document it.
7. **Cause mix**: defining event (from `Events_Sequence` defining-event flag) × mission contingency table; chi-square, standardised residuals, Holm correction; collapse rare categories first.
8. **Trend (Q4), replicate then extend**:
   - *Replicate*: using 2005–2015 accidents (Pre2008 + avall) and FAA rotorcraft hours, compute the average fatal and total accident rates and test for a trend. Compare against Saleh et al. (~0.7 fatal, ~4.8 total per 100k; no significant improvement). Write the comparison and any definitional differences in `docs/replication.md`. Closeness here is a second validation of the pipeline.
   - *Extend*: same model on 2005–2024, plus interrupted time series (post-2016 level/slope change). Treat 2011 as described in §4.
   - Do a power/minimum-detectable-effect calculation: what size of change could ~20 years of data detect? If the answer is "only large changes", say so plainly. A non-significant result is not proof of no change.
   - For Q3, replicate the published air-ambulance severity factors on 2008–2024 air-ambulance accidents with **few predictors** (that subgroup is small), then fit the all-mission model.
9. **Credibility table (Q5)**: limited-fluctuation credibility, Z = min(1, sqrt(n / n_full)); derive n_full from the classical standard (e.g. 1,082 claims for ±5% at 90%) and also show a looser standard; explain the choice. Output `mart.credibility_rates` (mission, raw rate, Z, credibility-weighted rate, CI).
10. **Frequency × severity view**: expected fatal accidents per 100k hours = rate × P(fatal | accident), with intervals.

**No machine learning.** If you think a non-GLM method would genuinely add value, ask me first and justify it.

---

## 7. Power BI (you build it under my direction; I connect, review and check every number)

Updated 2026-12-10: the semantic model is built through Microsoft's Power BI Modeling MCP server and checked with DAX queries; the report pages are written as PBIR files (Power BI Project) while Desktop is closed. I connect Desktop to PostgreSQL (I type the password), review every page and export the PDF. Route and steps: `powerbi/build_guide.md`. Produce:
- `powerbi/model_spec.md`: which views to import, relationships (cardinality and direction), why two fact tables share dimensions, star-schema diagram.
- `powerbi/measures.dax`: all measures with comments, at minimum: `Accidents`, `Fatal Accidents`, `Hours`, `Accident Rate per 100k`, `Fatal Rate per 100k`, `Severity %`, `Rolling 5-yr Rate`, `Credibility-Weighted Rate`, `Rate vs Portfolio Avg`.
- `powerbi/build_guide.md`: click-by-click instructions in simple language for 3 pages: (1) Overview with rates by mission + CI error bars + USHST validation card; (2) Frequency × Severity scatter by mission; (3) Drill-down mission → phase → defining event with narrative excerpts. Include slicers, tooltips, consistent theme (`powerbi/theme.json`).
- Deliverables: `powerbi/heli_risk.pbip` with its `.Report/` and `.SemanticModel/` folders, `powerbi/heli_risk.pbix`, `powerbi/heli_risk.pdf`, page images in `docs/img/`.

## 8. Excel underwriting calculator

Build `excel/underwriting_calculator.xlsx` with openpyxl from `mart.credibility_rates`:
- Sheet `Inputs`: an operator's annual hours per mission (structured table, data validation, named ranges).
- Sheet `Rates`: credibility-weighted rates + CIs (structured table, refreshed by `python -m heli export-excel`).
- Sheet `Results`: expected accidents and fatal accidents per year with low/high bands using `XLOOKUP`/`SUMPRODUCT`; clear formatting; notes on assumptions.
- Desktop-only features I will add myself following your `excel/build_guide.md`: a two-way **Data Table** (total hours × share of high-risk mission) and **Goal Seek** ("how many air-medical hours until expected fatal accidents reach X"). Excel for the web cannot create these.

---

## 9. Repository structure

```
heli-risk-segmentation/
  CLAUDE.md
  README.md
  requirements.txt  .env.example  .gitignore  .pre-commit-config.yaml
  data/            (gitignored) raw/ interim/   + SNAPSHOT.md (committed)
  reference/mission_crosswalk.csv
  sql/01_raw/ 02_clean/ 03_mart/ 04_checks/ 05_views/
  src/heli/        __main__.py ingest.py crosswalk.py rates.py models.py export.py db.py
  notebooks/       01_quality 02_validation 03_rates 04_glm 05_severity 06_causes_trend
  powerbi/         model_spec.md measures.dax build_guide.md theme.json (+ .pbip folders, .pbix, .pdf)
  excel/           underwriting_calculator.xlsx build_guide.md
  docs/            data_dictionary.md data_quality_report.md sample_size.md validation.md
                   replication.md prior_work.md methodology.md
                   decision_memo.md (→ PDF) learning/phase-N.md img/
  tests/
```

## 10. Phases and gates

Work one phase at a time. At the end of each phase: run all checks/tests, commit in small logical commits, write the learning note, and **report to me with a short summary + what I need to do**. Do not start the next phase until I say so.

- **Phase 0 — Environment.** Check what is installed (Python, Git, PostgreSQL, ODBC drivers, WSL). List what I must install with exact links/steps. Create repo skeleton, venv, `.gitignore`, `.env.example`, pre-commit. Ask me to create the GitHub repo and authenticate.
- **Phase 1 — Data acquisition + make-or-break tests.** Download/snapshot NTSB and FAA data (ask me if blocked). Inventory MDB tables, row counts, code lists. Load `raw`. Also download Pre2008.zip. Draft the crosswalk and report coverage. Run the sample-size check (§6.0) and validation (§6.2). **Gate: I review crosswalk, sample sizes and validation before anything else is built.**
- **Phase 2 — Clean + mart + checks.** Data dictionary, data-quality report.
- **Phase 3 — Frequency + uncertainty + rate GLM** (§6.3–6.5).
- **Phase 4 — Severity, causes, trend, credibility** (§6.6–6.10).
- **Phase 5 — Power BI prep + Excel calculator.**
- **Phase 6 — Decision memo (2 pages), README, methodology, reproducibility run from a clean clone, final interview prep note.**

## 11. Final deliverable standards

- **README first screen:** the business question, the 3 headline findings (with numbers and intervals, only from executed code), who should act and how, limitations, how to reproduce in ≤ 5 commands, data sources with attribution (NTSB, FAA).
- **Decision memo:** written for an underwriting head — recommendation first, evidence second, limitations third. Plain English.
- **Limitations to state:** exposure is a survey estimate; accidents ≠ all incidents; associations ≠ causation; U.S. results may not transfer to India; mission crosswalk is a judgement call (documented).
- **Honesty rules:** never invent a finding, never round a result to sound better, never describe something as "novel" beyond §2. If a hypothesis is not supported, say so — a null result honestly reported is fine.
- Charts: titled with the finding, labelled units, CIs shown wherever a rate is shown.

## 12. CV (for later)

When Phase 6 is done, propose 3 CV bullets using real results, without exaggeration, and update `docs/learning/interview_prep.md`.
