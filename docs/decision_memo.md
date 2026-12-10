# Decision memo: pricing U.S. civil helicopter cover by mission

**To:** Head of Aviation Underwriting · **Re:** hull and liability rating for helicopter operators ·
**Data:** NTSB accidents and FAA flight-hour survey, 2008-2024 (U.S. civil helicopters, no public-use aircraft)

## Recommendation

1. **Rate by mission segment, not by regulatory Part alone.** Accident frequency differs
   by a factor of about 25 between the safest and riskiest missions. Use the mission rate
   card (`excel/underwriting_calculator.xlsx`, sheet `Rates`) as the base frequency.
2. **Price frequency and severity separately.** The missions that crash least often are
   not the ones whose crashes are least deadly. Air medical is the clearest case: low
   frequency, highest share of fatal accidents. Hull (aircraft) and liability (people)
   rankings also differ.
3. **Add three questions to the application:** share of hours flown **at night**, exposure
   to **instrument (IMC) weather**, and **pilot time in the helicopter type**, plus the
   piston / turbine split of the fleet.
4. **Use each mission's own rate with its 95% interval,** and quote the interval, not just
   the point rate, for the seven missions flagged "Thin". Do not use classical
   limited-fluctuation credibility to shrink the rates; it would over-price safe segments.
5. **Do not build a safety-improvement trend into the rates.** The fatal accident rate has
   shown no detectable decline since 2005.

## Evidence

**Frequency differs strongly by mission** (accidents per 100,000 flight hours, 2008-2024
excl. 2011, 95% interval including FAA survey error; portfolio 3.75, 3.57-3.93):

| Mission | Accident rate | Fatal accident rate | % of accidents fatal | Data |
|---|---|---|---|---|
| Personal | 24.52 (22.13-27.10) | 4.60 | 18.8 | Adequate |
| Other aerial work | 9.22 (7.24-11.62) | 2.16 | 23.5 | Thin |
| Aerial application | 7.01 (6.22-7.88) | 0.76 | 10.8 | Adequate |
| Other (positioning, ferry, ...) | 5.97 (4.97-7.14) | 0.99 | 16.5 | Thin |
| Instruction | 4.78 (4.29-5.32) | 0.31 | 6.4 | Adequate |
| External load | 4.54 (3.71-5.52) | 1.01 | 22.2 | Thin |
| Business / charter | 1.97 (1.66-2.31) | 0.45 | 22.8 | Thin |
| Air tour | 1.67 (1.30-2.12) | 0.30 | 17.8 | Thin |
| Air medical | 1.39 (1.15-1.66) | 0.44 | 31.7 | Thin |
| Aerial observation | 1.00 (0.80-1.23) | 0.21 | 21.1 | Thin |

The difference is far beyond chance (negative-binomial model, likelihood-ratio test for
mission chi-square 308 on 9 df, p = 4.5e-61). Holding engine type and year equal, personal
flying still has 14.5 (10.7-19.7) times the accident rate of aerial observation, and piston
helicopters 3.06 (2.62-3.58) times the rate of turbines in the same mission.

**Severity ranks missions differently.** Air medical has the highest fatal share among
its accidents, 31.7% (23.6-40.7%), yet ranks 9th of 10 on frequency. Instruction
crashes are common but rarely fatal (6.4%). For cover, aerial application ranks 4th on
helicopters destroyed but 8th on fatalities onboard; air tour 9th and 5th, because tour
accidents carry more people (0.71 fatalities per accident vs 0.32 portfolio). Price hull
and liability loads per mission, not one combined relativity.

**Conditions that make an accident fatal** (logistic regression, 2,029 accidents, odds of a
fatal outcome given an accident, holding mission, phase, engine and pilot hours equal):
instrument weather (IMC) **7.8 times** (4.1-14.6), night **2.1 times** (1.3-3.3); each
doubling of pilot hours in type 0.92 (0.86-0.99). These replicate the direction of the
published air-ambulance studies (Baker et al. 2006).

> **Important limit (D-019).** The FAA publishes no flight hours by day/night or by
> weather, so these factors can only be used as **severity** loadings (how deadly an
> accident is), not as **frequency** loadings (how often night or IMC flying leads to an
> accident). The calculator therefore cannot price night or IMC hours directly.

**Why own rates, not credibility-shrunk rates.** Classical limited-fluctuation credibility
(1,082 claims for full credibility) gives no mission full weight and pulls air medical from
1.39 to 2.95, well outside its own interval (1.15-1.66); for 8 of 10 missions the
shrunk interval does not even overlap the mission's own. A variance-based check (Bühlmann-Straub) finds the missions differ so much that
each deserves almost all the weight on its own experience (Z = 0.95-0.99). "Thin" (fewer than 271 accidents) means
"quote the interval", not "shrink the rate".

**No trend credit.** Fatal accident rate 2005-2024: 0.992 per year (0.975-1.010), p = 0.38.
No change after the 2016 industry safety push (joint test p = 0.30). The data could only
have detected a large change (a level shift of 45% down or 83% up), so "no evidence of
change" is not proof of no change.

**Example (calculator).** An operator flying 3,000 h air medical, 1,500 h air tour, 800 h
external load and 500 h charter a year expects 0.113 accidents a year (about one every
9 years) and 0.028 fatal accidents a year.

## Limitations

- **Exposure is a survey estimate.** Its sampling error is included in every interval
  (it widens them by only 1-6%); reporting bias in FAA hours cannot be measured.
- **Public-use flying is in the hours but not in the accidents.** FAA does not split it by
  mission, so air medical, aerial observation and aerial application rates are likely
  **too low**. Treat their point rates as a floor.
- **Air-medical positioning flights** are counted as air medical (40 accidents). Moving
  them out lowers the air-medical rate from 1.39 to 0.94.
- **Accidents are not claims.** No minor incidents, no claim costs: a destroyed trainer and
  a destroyed twin-engine air ambulance count the same.
- **Associations, not causes.** The odds ratios describe which accidents were fatal; they do
  not prove what removing a condition would achieve.
- **The mission mapping is a judgement call** (NTSB purpose codes to FAA survey categories),
  documented row by row.
- **U.S. data only.** Results may not transfer to other markets (e.g. India).

*Sources: `docs/frequency_results.md`, `severity_results.md`, `credibility_results.md`,
`trend_results.md`, `replication.md`, `decisions.md` (D-004, D-008, D-016, D-019), all
generated by `python -m heli analysis`. Method: `docs/methodology.md`.*
