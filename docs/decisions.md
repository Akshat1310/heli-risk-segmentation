# Decision log

Every judgement call that changes a number goes here: what was decided, why, what it costs,
and how we check that it does not drive the results. Newest first. If a decision is ever
reversed, add a new entry; do not edit the old one.

---

## D-001 to D-004: Phase 1 gate decisions (2026-12-03)

Approved by the project owner ("go with your recommendations") after reviewing the Phase 1
gate report. Evidence: `docs/validation.md`, `docs/sample_size.md`.

### D-001: Experimental (amateur-built) helicopters are excluded from rates and kept in severity models

**Decision.** Accidents of helicopters with NTSB `homebuilt = 'Y'` are left out of every
*rate* (accidents per 100,000 hours: Q1, Q4, Q5, frequency x severity). They stay in the
*severity* models (Q2, Q3) and the cause-mix tables, which use no flight hours, with an
`experimental` flag available as a control. Both counts are always reported side by side.

**Why.**
- A rate only makes sense if the numerator and denominator cover the same aircraft.
  The FAA survey reports experimental aircraft hours in a separate "Experimental" row that is
  not split into helicopters vs airplanes, so their hours are **not** in the rotorcraft total.
  Counting their accidents against rotorcraft hours would inflate every rate.
- The size of the effect is not trivial: 109 accidents in 2008-2024 (5.3% of all), almost
  all under Part 91 and mostly personal flying. This is the most likely reason our Part 91
  fatal rate sits just above USHST's interval.
- Severity (P(fatal | accident)) needs no hours, so excluding them there would just throw
  away data.

**What it costs.** Our annual counts are ~5% below USHST's (USHST evidently includes them):
2017 = 114 vs 123, 2018 = 114 vs 121. The validation tables therefore show both variants,
and the "incl. experimental" figure is the one compared with USHST counts.

**Check.** Phase 3 reports the all-mission rate both ways once, to show the size of the
effect on rates.

### D-002: Public-use flight hours are subtracted from the all-mission rotorcraft total

**Decision.** For the **all-mission** rate (Q4 trend and the portfolio average), the
denominator is FAA rotorcraft total hours **minus** FAA Table 3.3 public-use rotorcraft
hours. For **mission-level** rates no subtraction is possible (Table 3.3 is not split by use),
so segment rates use the full hours and the resulting bias is stated.

**Why.**
- We exclude public-use accidents (police, state, federal aircraft) from the numerator,
  following USHST's definition ("not public aircraft").
- The FAA questionnaire (CY2024 Appendix B, Q6 and Q8, transcribed in
  `reference/faa_use_definitions.md`) asks for all hours by use category, and *separately*
  what share was flown for a government function. So public-use hours sit inside the use
  categories. Leaving them in the denominator while removing their accidents would make
  rates look lower than they are.
- Where a correction is possible we make it; where it is not, we say so instead of guessing
  a split.

**What it costs.** Segment rates are biased slightly **low**, most for segments where
government flying is common (aerial observation, e.g. police patrol; air medical; possibly
firefighting under aerial application). The decision memo will state this.

**Still to verify in Phase 2.** That Table 3.3 has a public-use rotorcraft row with a
standard error in every survey year 2005-2024. If a year lacks it, that year's total is not
adjusted and is flagged.

### D-003: 2011 is handled exactly as CLAUDE.md section 4 specifies

**Decision.**
- **Mission-level rates:** 2011 is excluded from both numerator and denominator (the FAA has
  no use-category split for 2011).
- **All-mission total (Q4 trend):** use the FAA Aerospace Forecast's rotorcraft-hours
  estimate for 2011, flagged in every table, **plus** a sensitivity run that drops 2011.
  If the forecast figure cannot be found in an official FAA source, 2011 is dropped and
  that is reported.

**Why.** The project brief already sets this rule, and it is sound: a trend test over
2005-2024 loses power with a gap, while a forecast estimate is a model projection (no
survey, no standard error) and must never be presented as a measurement. Running the
analysis both ways shows whether the one estimated year changes the conclusion.
(Correction: the Phase 1 gate report described "leaving 2011 out" as the current choice;
that was only the provisional handling in the gate reports, not the final rule.)

### D-004: Mission crosswalk judgement calls are confirmed

All rules and their reasons are in `reference/mission_crosswalk.csv`; the FAA definitions
they rely on are in `reference/faa_use_definitions.md`. The four calls the owner confirmed:

| Call | Decision | Reason | Check |
|---|---|---|---|
| Positioning legs of air-ambulance helicopters (`air_medical = Y`, purpose POSI) | AIR_MED | An EMS helicopter is dedicated to that mission; its operator most likely reports all its hours as air medical, so its accidents belong with those hours. | Sensitivity: move these 40 accidents (2008-2024) to OTHER and re-run the AIR_MED rate. |
| All other positioning and ferry flights | OTHER | The FAA questionnaire explicitly puts "positioning flights ... ferrying" in Other. Matching the denominator's own definition is the rule. | - |
| Firefighting (purpose FIRF), even under Part 133 | AERIAL_APP | The questionnaire lists "fire fighting including forest fires" under Other Aerial Application, not External Load. | - |
| Part 135 accidents with no purpose code and no air-medical / sightseeing flag | BUSINESS_CHARTER | NTSB does not record purpose for most Part 135 flights. What remains after air medical and tours is on-demand charter or cargo, which is the FAA's "Air Taxi" definition. | - |

**Why segments are broader than FAA columns.** Business w/o crew, Business w/ crew and
Air Taxi are merged (NTSB cannot tell crew status apart); Aerial App Ag and Other are merged
(NTSB "AAPL" covers both); GA and Part 135 air medical, and GA sightseeing and Part 135 air
tours, are merged (same mission, different rulebook). No FAA column is used by two segments
(an automated test enforces this), so no hour is counted twice.

**Coverage.** 100% of 2008-2024 accidents map to a segment; every segment has at least 77
accidents, so the "merge segments with < 30 accidents" rule triggered no merges.

---

## Earlier technical choices (recorded for completeness)

| Choice | Reason | Where |
|---|---|---|
| Study period 2008-2024 for rates | Last year with FAA hours is 2024; 95% of 2024 investigations have findings vs 66% for 2025 | `docs/validation.md` |
| 2005-2007 from Pre2008.mdb only for counts | Older coding regime; findings/cause codes not comparable | CLAUDE.md section 4 |
| Raw layer is an exact copy (no pandas in the copy path) | pandas silently turned integer columns with blanks into decimals | `src/heli/load_raw.py` |
| FAA CY2023 column override | Headers shifted vs data; proven by sums (see code comment) | `src/heli/faa.py` |
| 2005-2010 rotorcraft total = piston + turbine | No total row published; SE combined assuming independence | `src/heli/faa.py` |
