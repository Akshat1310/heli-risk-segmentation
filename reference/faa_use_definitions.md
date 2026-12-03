# FAA survey use-category definitions (source for the crosswalk rationale)

Source: FAA General Aviation and Part 135 Activity Survey CY2024, Appendix B, Figure B.1
(Single Aircraft Questionnaire), question Q6, page 3 of `data/raw/faa/cy2024_appendix_b.pdf`
(scanned image; transcribed by hand 2026-12-03). Q6 asks what percent of the aircraft's
total hours in the year were flown in each category; the percentages sum to 100%.
Earlier years' questionnaires were not checked word by word (see note at the end).

| Table 3.2 column | Questionnaire wording (short) | Our code |
|---|---|---|
| Personal | Personal/Recreation: flying for personal reasons (excludes business transportation) | ga_personal |
| Instructional | Flying under the supervision of a flight instructor, incl. student solo. **Excludes positioning, proficiency, training, ferrying, sales demos** | ga_instructional |
| Business w/o crew | Business transportation without a paid flight crew | ga_business |
| Business w/ crew | Business transportation with a paid flight crew (incl. fractional ownership) | ga_corporate |
| Air Med (GA) | Air ambulance, rescue, organ transport, EMS. **Excludes AMS under Part 135** | ga_air_med |
| Sight See | Commercial sightseeing under **Part 91** | ga_sightseeing |
| Aerial Obs | Aerial mapping/photography, patrol, search and rescue, hunting, traffic advisory, ranching, surveillance, oil and mineral exploration | ga_aerial_obs |
| Aerial App Ag | Aerial application in agriculture and forestry (fertilizer, pesticide) | ga_aerial_app_ag |
| Aerial App Other | Public-health spraying, cloud seeding, **fire fighting incl. forest fires** | ga_aerial_app_other |
| External Load | Operations under **Part 133** (hoist, hauling logs, etc.) | ga_external_load |
| Other Work | Construction work (not Part 135), parachuting, aerial advertising, glider towing | ga_other_work |
| Other | **Positioning flights, proficiency flights, training, ferrying, sales demos** | ga_other |
| Air Taxi (Part 135) | On-demand passenger and all-cargo ops (excl. air tours, AMS, scheduled) | p135_air_taxi |
| Air Tours (Part 135) | Commercial sightseeing under Part 135 | p135_air_tours |
| Air Med (Part 135) | Air ambulance / rescue / organ transport / EMS under Part 135 | p135_air_med |
| (Commuter) | Part 135 scheduled passenger service: on the questionnaire but no column in Table 3.2 | - |

## Implications for the crosswalk
1. NTSB "Positioning" (POSI) and "Ferry" (FERY) flights belong in FAA **Other**, not in the
   mission the positioning leg supports. Exception considered: air-medical positioning legs
   flagged `air_medical = 'Y'` - see crosswalk rationale.
2. NTSB "Fire Fighting" (FIRF) belongs in **Aerial App Other**.
3. Q8 asks separately for the share of hours flown for a government function (public use).
   So **public-use hours are included inside the Q6 categories** (Table 3.3 reports them
   separately as an overlap, by aircraft type only). We exclude public-use accidents from
   the numerator, so a matching adjustment of the denominator must be decided (open question).

## Not yet checked
Questionnaires for earlier years (2005-2023) may word categories differently (e.g. "Corporate"
before 2015). Table 3.2 column names show the same 15 categories in every year 2005-2024.
