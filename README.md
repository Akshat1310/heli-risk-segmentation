# U.S. Helicopter Operations Risk Segmentation

**Business question.** An aviation insurer prices hull and liability cover for U.S. civil
helicopter operators. How much should rates differ by **mission** (air medical, air tour,
aerial application, external load, instruction, personal, ...), which risk factors belong on
the application form, and where is a segment's data too thin to price on its own?

**Data:** 1,823 NTSB helicopter accidents against 48.7 million FAA-estimated flight hours,
2008-2024 (U.S. civil helicopters; public-use and experimental aircraft excluded from rates).

## Headline findings

All numbers come from executed code in this repository (`python -m heli analysis`);
intervals are 95%.

1. **Accident frequency differs about 25-fold by mission.** Personal flying has
   **24.52 accidents per 100,000 hours (22.13-27.10)**, aerial observation **1.00
   (0.80-1.23)**; portfolio 3.75 (3.57-3.93). Intervals include the FAA survey error in the
   hours. The difference is far beyond chance (negative-binomial GLM, LR test for mission
   chi-square 308 on 9 df, p = 4.5e-61); piston helicopters have **3.06 (2.62-3.58)** times
   the turbine rate within the same mission.
   [details](docs/frequency_results.md)
2. **Severity ranks missions differently from frequency.** Air medical has the highest
   share of fatal accidents, **31.7% (23.7-40.6%)**, but ranks 9th of 10 on accident rate.
   Given an accident, **instrument weather (IMC) multiplies the odds of a fatal outcome by
   7.8 (4.1-14.6)** and **night by 2.1 (1.3-3.3)**, holding mission, phase, engine and pilot
   hours equal. [details](docs/severity_results.md)
3. **No detectable improvement in the fatal accident rate, 2005-2024:** rate ratio
   **0.992 per year (0.975-1.010), p = 0.38**, and no change after USHST's 2016 safety push
   (joint test p = 0.30). This replicates Saleh et al.'s 2005-2015 result (our fatal rate
   0.69 (0.61-0.78) vs their ~0.7). But 20 years of data could only detect large changes
   (a 45% fall or 83% rise in level), so this is not proof of no change.
   [details](docs/trend_results.md), [replication](docs/replication.md)

## Who should act, and how

- **Underwriting team:** rate by mission using the rate card, with separate frequency and
  severity (hull vs liability) loads; ask applicants about night flying, IMC exposure,
  pilot time in type and piston/turbine fleet; quote the interval for the 7 missions
  flagged "Thin" (fewer than 271 accidents); do not assume a downward safety trend.
  Full reasoning: **[decision memo](docs/decision_memo.md)** ([PDF](docs/decision_memo.pdf)).
- **Operator safety managers:** the drill-down by flight phase and defining event (Power BI
  page 3, [cause mix](docs/severity_results.md#4-cause-mix-defining-event-x-mission-section-67))
  shows each mission's typical accident pattern, e.g. wire strikes in aerial application.

## Deliverables

| What | Where |
|---|---|
| Decision memo (2 pages) | [docs/decision_memo.md](docs/decision_memo.md), [PDF](docs/decision_memo.pdf) |
| Excel underwriting calculator (hours in, expected accidents / fatal accidents / hull losses out, with bands; includes a Data Table, guide for Goal Seek) | [excel/underwriting_calculator.xlsx](excel/underwriting_calculator.xlsx), [guide](excel/build_guide.md) |
| Power BI report (3 pages: overview, frequency x severity, drill-down) | [PDF](powerbi/heli_risk.pdf), project in [powerbi/](powerbi/) ([model spec](powerbi/model_spec.md), [measures](powerbi/measures.dax)) |
| Methodology and decision log | [docs/methodology.md](docs/methodology.md), [docs/decisions.md](docs/decisions.md) |
| Validation against published figures | [docs/validation.md](docs/validation.md), [docs/replication.md](docs/replication.md) |

![Power BI overview: accident rate by mission with 95% intervals](docs/img/p5_pbi_overview.png)

More pages: [frequency x severity](docs/img/p5_pbi_freq_severity.png) ·
[drill-down](docs/img/p5_pbi_drilldown.png).

## Limitations

- **Exposure is a survey estimate.** FAA hours carry sampling error (included in every
  interval) and possible reporting bias (not measurable).
- **Public-use hours are inside the mission hours** but public-use accidents are excluded,
  so air medical, aerial observation and aerial application rates are likely too low.
- **No flight hours by night or weather exist** (FAA does not publish them), so night and
  IMC are severity factors only, not frequency rates ([D-019](docs/decisions.md)).
- **Accidents are not claims:** no minor incidents and no claim costs.
- **Associations, not causation.**
- **The mission crosswalk is a judgement call,** documented row by row in
  [reference/mission_crosswalk.csv](reference/mission_crosswalk.csv).
- **U.S. results may not transfer** to other markets such as India.

## Reproduce

Prerequisites (Windows 11): Python 3.14 64-bit, PostgreSQL 16+, Microsoft Access ODBC
driver 64-bit ([docs/setup.md](docs/setup.md)). Then, in PowerShell from the repo folder:

```powershell
py -3.14 -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt; pip install -e .
copy .env.example .env   # then set PGPASSWORD in .env
python -m heli all       # download-check, load-raw, build-clean, build-mart, checks, analysis, export-excel
python -m pytest
```

`python -m heli memo-pdf` reprints the memo PDF (needs Microsoft Edge). Two things to know:

- One source, the FAA Aerospace Forecast PDF (2011 hours), refuses scripted downloads.
  `download-check` prints its URL and target folder; save it there in a browser and rerun.
- NTSB refreshes `avall.zip` every month, so a new download can differ slightly from the
  snapshot used here (2026-12-03). [data/SNAPSHOT.md](data/SNAPSHOT.md) lists the SHA-256
  of every file used. NTSB plans to replace the bulk downloads with an API on 5 April 2027.

## Prior work

This project replicates and extends published work; it claims no new safety findings.
Full list with links: [docs/prior_work.md](docs/prior_work.md).

- **USHST** publishes fatal accident rates per 100,000 hours by 14 CFR **Part** (CY2021-2025:
  Part 91 0.58, Part 133 0.58, Part 135 0.38, Part 137 1.4) and annual accident rates.
- **Saleh et al. (PLOS One 2019):** fatal rate ~0.7 and total rate ~4.8 per 100,000 hours,
  2005-2015, with no statistically significant improvement.
- **Los Angeles Times (2018):** fatal rates by helicopter model, 2006-2016.
- **Baker et al. (2006)** and **FAA report AM-21/19:** what makes air-ambulance accidents
  fatal (post-crash fire, weather, darkness), by logistic regression.
- **VAI / USHST dashboards:** accident counts and shares by industry sector, not rates.

**What this project adds:** (1) rates by **mission**, not only by Part; (2) **frequency and
severity modelled separately**, as insurers price them; (3) **FAA survey error propagated**
into every rate; (4) a **decision artefact**: rate card with credibility flags, Excel
calculator, Power BI report and memo.

## Data sources and attribution

- **NTSB** Aviation Accident Database, <https://data.ntsb.gov/avdata/> (`avall.zip`,
  `Pre2008.zip`), U.S. National Transportation Safety Board.
- **FAA** General Aviation and Part 135 Activity Survey, CY2005-CY2024,
  <https://www.faa.gov/data_research/aviation_data_statistics/general_aviation>, and FAA
  Aerospace Forecast FY2013-2033 (2011 rotorcraft hours), U.S. Federal Aviation
  Administration.

Both are U.S. government works. Raw files are not redistributed here; download them with
`python -m heli download-check`.

## Repository map

`src/heli/` Python pipeline and statistics · `sql/` PostgreSQL (`02_clean`, `03_mart`,
`04_checks`, `05_views`, `06_outputs`, `07_output_checks`) · `reference/` crosswalk and
grouping files · `notebooks/` thin notebooks that call `src/` · `docs/` results, decisions,
learning notes · `tests/` pytest · `powerbi/`, `excel/` deliverables.
