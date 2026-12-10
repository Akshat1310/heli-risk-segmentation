# Prior work

This project **replicates and extends** published work on U.S. helicopter safety. It does
not claim new safety findings. This page lists what was already known before we started,
so that it is clear which parts are ours. The comparison of our numbers with these sources
is in [`validation.md`](validation.md) (USHST counts and rates) and
[`replication.md`](replication.md) (Saleh et al., Baker et al., FAA AM-21/19).

## 1. Published rates (exposure-adjusted)

| Source | What it publishes | Link |
|---|---|---|
| U.S. Helicopter Safety Team (USHST), Dec 2025 notice | 5-year fatal accident rates per 100,000 flight hours **by 14 CFR Part**, CY2021-2025: Part 91 = 0.58, Part 133 = 0.58, Part 135 = 0.38, Part 137 = 1.4. Scope: U.S.-registered helicopters operating in the U.S. and its territories (incl. offshore), not public aircraft. | https://www.faasafety.gov/spans/noticeView.aspx?nid=14771 |
| USHST preliminary annual figures | 2017: 123 accidents, accident rate 3.55 per 100k hours (fatal 0.59). 2018: 121 accidents, rate 3.62, 24 fatal accidents. | (same programme) |
| Saleh et al., PLOS One 2019, "Maintenance and inspection as risk factors in helicopter accidents" | On 2005-2015 data: U.S. civil helicopter fatal accident rate ~0.7 per 100k hours since 2005 with **no statistically significant improvement**; total accident rate ~4.8 per 100k. | https://doi.org/10.1371/journal.pone.0211424 |
| Los Angeles Times data desk (2018) | Fatal accident rates **by helicopter model**, 2006-2016. Robinson Helicopter disputed the FAA flight-hour estimates used as the denominator. | https://nbviewer.jupyter.org/github/datadesk/helicopter-accident-analysis/tree/master/notebook.ipynb |

## 2. Published counts and shares (not exposure-adjusted)

Vertical Aviation International and USHST rotorcraft dashboards show accident **counts and
shares** by industry sector (personal, air ambulance, air tour, aerial application, ...).
As far as we found, they do not publish accident rates per flight hour by sector.

## 3. Published severity studies (what makes an accident fatal)

| Source | Data and method | Main result |
|---|---|---|
| Baker et al., "EMS Helicopter Crashes: What Influences Fatal Outcome?", Ann Emerg Med 2006 | NTSB, 1983-2005, 182 air-ambulance crashes (39% fatal); logistic regression | Post-crash fire OR 16.1 (95% CI 5.0-51.5); bad weather and darkness also raise the odds of a fatal outcome. https://stacks.cdc.gov/view/cdc/191782 |
| FAA report DOT/FAA/AM-21/19, "Medical Helicopter Accident Review" | EMS vs non-EMS helicopter accidents, 1999-2017; logistic regression | Visibility / darkness and pilot decision-making discussed as fatality factors. https://libraryonline.erau.edu/online-full-text/faa-aviation-medicine-reports/AM21-19.pdf |
| Saleh group, PLOS One 2020, "Statistical learning for turboshaft helicopter accidents using logistic regression" | Logistic regression on helicopter configuration | Configuration features associated with accidents. |
| Later air-ambulance (HEMS) fatality studies | Bayesian logistic regression (2005-2018); XGBoost (2025) | We deliberately use no machine learning (GLMs only), so these are noted, not replicated. |

## 4. What this project adds (and nothing more)

1. **Segmentation by mission**, not only by regulatory Part: 10 mission segments built from
   NTSB flight-purpose codes and matched to FAA survey use categories
   (`reference/mission_crosswalk.csv`).
2. **Frequency and severity modelled separately**, as insurers price them: accidents per
   100,000 hours (Poisson / negative-binomial GLM) and P(fatal | accident) (logistic
   regression).
3. **Uncertainty in the denominator propagated**: FAA hours are survey estimates with
   standard errors, carried into every rate by Monte Carlo.
4. **A decision artefact**: a rate card with intervals and credibility flags, an Excel
   underwriting calculator, a Power BI report and a decision memo.

How the two replication questions are framed:

- **Q3 (severity factors)** replicates Baker et al. on 2008-2024 air-ambulance accidents
  with their three factors, then extends the model to all missions.
- **Q4 (trend)** first reproduces Saleh et al.'s 2005-2015 rates and their "no significant
  improvement" result, then extends the series to 2024 and tests for a change after
  USHST's 2016 push.
