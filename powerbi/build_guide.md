# Power BI build guide

Everything the report needs already exists in PostgreSQL. Read `powerbi/model_spec.md`
once first (10 minutes): it explains *why* the model looks the way it does, and
interviewers ask about that more than about the clicks.

## Build route used (2026-12-10)

The report is built with an AI assistant (Claude Code) under your direction, the same way
as the campaign-ROI-reports report. Who does what:

| Step | Who | What |
|---|---|---|
| A | you | Part 0 and Part 1 below: install Desktop, connect to PostgreSQL (you type the password in Desktop, never in chat), tick the views, **Load**, save as `powerbi/heli_risk.pbix`, keep Desktop open. |
| B | Claude, via Microsoft's Power BI Modeling MCP server | Parts 1.7 to 4: rename tables, check column types, delete guessed relationships and create the ten in `model_spec.md` section 2, hide fact keys, sort by `sort_order`, create `_Measures` with every measure in `measures.dax` and its format. |
| C | Claude | Part 5 as **DAX queries** (a slicer is simulated with `TREATAS`): every number in `model_spec.md` section 5, plus `Rate vs Portfolio Avg` = 6.55 (Personal) and 0.37 (Air Med). Not done until all match. |
| D | you | **Ctrl+S** in Desktop (MCP edits live in memory until saved). **File > Save as > Power BI project (.pbip)** as `powerbi/heli_risk.pbip`. Close Desktop. |
| E | Claude | Writes the three pages below as PBIR JSON in `powerbi/heli_risk.Report/` (the MCP server cannot edit visuals) and validates them against Microsoft's published schemas. **Desktop must stay closed** while the files are written: a save in an open Desktop overwrites them. |
| F | you + Claude | You open `heli_risk.pbip`, send screenshots of each page; Claude fixes and you reopen, until every page is right. |
| G | you | Part 6: save as `.pbix` too, export the PDF. Claude renders the page images from the PDF and checks every number on it against `docs/`. |

After the build Claude lists every annotation in the model (Desktop's standard ones, and
`PBI_ProTooling = ["MCP-PBIModeling"]` added by the MCP server) and removes none.

**Your ownership work (about 30 minutes, after G):** delete and retype `Rate Accidents`,
`Accident Rate per 100k` and `Rolling 5-yr Rate` yourself from this file; check the card
numbers again; then explain aloud why each relationship is one-to-many and single direction
(`model_spec.md` sections 2 and 3). In an interview, say that the assistant generated the
model edits and page files under your direction, and that you reviewed and checked every number.

Parts 1 to 5 below stay as the manual click-by-click reference: you need them to change the
report yourself, and to answer "how would you add a relationship?" live.

## Manual reference

Time needed by hand: about 3 hours the first time. Save often (Ctrl+S).

**Before you start:** run the whole pipeline once so every view exists:

```powershell
python -m heli all
```

(`build-mart` drops the Phase 5 views and `analysis` rebuilds them. If you ever refresh
Power BI between those two steps, the refresh fails with "relation does not exist".)

---

## Part 0. Install Power BI Desktop (you do this; free)

1. Open the **Microsoft Store** app, search **Power BI Desktop**, click **Get**.
2. Start it. If it asks you to sign in, you can close that box; signing in is only needed
   to publish online, which we do not do.

## Part 1. Connect to PostgreSQL and import

1. **Home > Get data > More... > Database > PostgreSQL database > Connect.**
2. Server: `localhost` . Database: `heli_risk` . Data Connectivity mode: **Import**. Click **OK**.
3. A credentials window opens. Choose the **Database** tab on the left. User name:
   `postgres`. Password: the one in your `.env` file (type it yourself). Click **Connect**.
4. If a box says the server does not support encrypted connections, click **OK**. That is
   expected: the database runs on your own PC.
5. The **Navigator** opens. Tick these 10 items (they are listed as `mart.xxx`):
   `v_pbi_fact_accident`, `v_pbi_fact_exposure`, `v_pbi_dim_year`, `dim_mission`,
   `dim_engine_type`, `dim_phase`, `dim_defining_event`, `dim_condition`,
   `v_mission_rate_card`, `v_validation_ushst`. Optional 11th: `v_rates_by_mission_year`.
6. Click **Load** (not Transform: we change nothing in Power Query; logic stays in SQL).
7. **Rename** each table to the short name in `model_spec.md` section 1: in the **Data**
   pane on the right, right-click the table > **Rename**. Example: `mart v_pbi_fact_accident`
   becomes `fact_accident`, `mart v_mission_rate_card` becomes `rate_card`.

## Part 2. Relationships (Model view)

1. Click the **Model view** icon on the far left (three linked boxes).
2. Power BI may have guessed some relationships. Open **Home > Manage relationships**,
   select every guessed one and **Delete**. We create them ourselves so we know each one.
3. **New relationship**, ten times, as in `model_spec.md` section 2. For each:
   * top table = the dimension (e.g. `dim_year`, column `year`);
   * bottom table = the fact (e.g. `fact_accident`, column `year`);
   * Cardinality **One to many (1:*)**, Cross filter direction **Single**, **Make this
     relationship active** ticked. OK.
   * The last one, `dim_mission[mission_key]` to `rate_card[mission_key]`, shows
     **One to one (1:1)** and **Both**: accept that.
4. Check: in the diagram, every fact has arrows coming in from the dimensions, and
   `validation` floats alone.
5. Tidy up (makes the field list readable): in each fact, right-click the key columns
   (`year`, `mission_key`, `engine_type_key`, `phase_key`, `defining_event_key`,
   `condition_key`) > **Hide in report view**. Users should slice by the dimension, not
   the fact column, or the other fact would not be filtered.
6. Sort missions in report order: **Table view** (grid icon) > `dim_mission` > click
   column `mission_name` > **Column tools > Sort by column > sort_order**. Do the same in
   `rate_card` (`mission_name` sorted by `sort_order`).

## Part 3. Measures

1. **Home > Enter data**. Name the table `_Measures`, click **Load**. (A table that only
   holds measures keeps them in one place.)
2. Open `powerbi/measures.dax` in VS Code. For each block: select `_Measures` in the Data
   pane, **Home > New measure**, delete the text in the formula bar, paste the block
   **from the measure name down to the end of the formula** (not the `//` comment lines
   above it), press **Enter**. Start with the Counts and Exposure sections: later measures use them.
3. After all are in, delete the dummy `Column1` of `_Measures` (right-click > Delete).
4. Formats (**Measure tools** ribbon, with the measure selected):
   * all `... per 100k`, `Rolling 5-yr Rate`, `Rate Card ...`, `Credibility-Weighted Rate`,
     `Portfolio Accident Rate`: **Decimal number**, 2 decimals;
   * `Severity %`, `Validation Gap %`: **Percentage**, 1 decimal;
   * `Accidents`, `Rate ...` counts, `Hours`: **Whole number**, thousands separator on;
   * `Credibility Z`, `Rate vs Portfolio Avg`: 2 decimals.
   * `Hours (label)`, `Accident Rate with CI (text)`, `Data Flag Colour`,
     `Validation Verdict`, `Validation Verdict Colour`: text, no format (they are built with
     `FORMAT(..., "en-US")` or return a hex colour).

## Part 4. Theme

**View > Themes > Browse for themes >** pick `powerbi/theme.json`. Blue `#257DE0` and
orange `#F47230` are the same colours as the Python charts in `docs/img/`.

## Part 5. Reconcile before you design (do not skip)

Put four **Card** visuals on a blank page: `Accidents`, `Rate Accidents`, `Hours`,
`Accident Rate per 100k`. Compare with the table in `model_spec.md` section 5
(1,945 / 1,823 / 48,672,749 / 3.75). Then a **Table** visual with `dim_year[year]`,
`dim_mission[mission_name]` and `Rolling 5-yr Rate`; filter the page to 2024 and check
Personal = 21.23 and Air Med = 1.02. If anything differs, a relationship is wrong (most
often: direction, or a fact joined to the wrong column). Fix it before going on, then
delete this page.

This step is your evidence in an interview that the DAX agrees with the SQL.

---

## Page 1: "Overview"

Goal: rates by mission with their 95% intervals, against the average, plus the USHST
validation.

1. Rename the page (double-click the tab at the bottom): `Overview`.
2. **Title text box** (Insert > Text box), large font:
   *"Personal flying has 6.5x the average helicopter accident rate; air medical 0.37x"*
   (`rate_card[accident_rate_vs_portfolio]`: 6.55 and 0.37).
   Subtitle, small: *"Accidents per 100,000 flight hours, U.S. civil helicopters,
   2008-2024 excl. 2011. Bars: 95% interval (exact Poisson + FAA survey error)."*
3. **Clustered bar chart** (horizontal bars):
   * Y-axis: `rate_card[mission_name]`; X-axis: `Rate Card Accident Rate`.
   * Sort: the `...` menu on the visual > **Sort axis > Rate Card Accident Rate >
     Sort descending**.
   * **Error bars**: select the visual > **Analytics** pane (magnifier icon) > **Error
     bars** > On. Upper bound: `Rate Card Accident Upper`. Lower bound: `Rate Card
     Accident Lower`. Bar style: whisker.
     (If your version has no Error bars option, update Power BI Desktop: it was added in 2023.)
   * Reference line: **Analytics > X-Axis constant line > Add line**, Value: click **fx** >
     Based on field `Portfolio Accident Rate`. Data label on, text "All missions 3.75".
   * Data labels on (Format > Data labels), 2 decimals.
   * Visual title: "Accident rate by mission, with 95% interval".
4. **KPI cards** across the top (Card visual, one measure each): `Rate Accidents`,
   `Hours (label)` (not `Hours`: an en-IN Windows locale would group it as 4,86,72,749),
   `Accident Rate per 100k`, `Fatal Rate per 100k`, `Hull-Loss Rate per 100k`,
   `Fatalities per 100k`.
5. **Line chart** "Trailing 5-year accident rate": X-axis `dim_year[year]`, Y-axis
   `Rolling 5-yr Rate`, Legend `dim_mission[mission_name]`. Years before 2012 are blank on
   purpose (a window needs 4 surveyed years). One accent colour per chart: Personal in
   blue `#257DE0`, every other mission in grey `#9AA5AD` (Format > Lines > Colors, per series).
6. **Slicers**: `dim_mission[mission_name]` (style: Dropdown) and
   `dim_engine_type[engine_type_name]` (Tile).
7. **Validation card**: a **Table** visual with `validation[year]`,
   `validation[ushst_accidents]`, `validation[our_accidents]`,
   `validation[accidents_gap_pct]`, `validation[ushst_accident_rate]`,
   `validation[our_accident_rate]`, `Validation Verdict`. Colour the verdict cell:
   Format > Cell elements > Background color > fx > Format style **Field value** >
   `Validation Verdict Colour` (the text stays, so it never relies on colour alone). Title: *"Validation: our counts are within 2.4% of
   USHST (2017-2018)"*. Tooltip text (Format > General > Title > subtitle or a small text
   box): "Rate gap in 2018 comes from hours: FAA survey 2.92M vs 3.34M implied by USHST
   (docs/validation.md)."
8. **Stop slicers from changing the interval bars.** Select the mission slicer >
   **Format** ribbon > **Edit interactions** > on the bar chart click the **None** icon
   (circle with a line). Repeat for the engine slicer. Do the same for the validation
   table. Click Edit interactions again to finish. Reason: the intervals belong to the
   full period and all engine types; a sliced bar with an unsliced interval would lie.
9. **Limitations and sources** text box at the bottom, small grey text:
   *"Limitations: flight hours are FAA survey estimates; accidents are not all incidents;
   associations are not causes; U.S. results may not transfer to other countries; the
   mission mapping is a documented judgement call (reference/mission_crosswalk.csv).
   Data: NTSB aviation accident database; FAA General Aviation and Part 135 Activity Survey."*

## Page 2: "Frequency x Severity"

Goal: show that frequency and severity rank missions differently (Q2).

1. New page `Frequency x Severity`.
2. Title text box: *"Air medical: 9th of 10 for accident rate, but the highest share of
   fatal accidents (32%)"*. Subtitle: "Each bubble is a mission; size = flight hours
   2008-2024. Hover for 95% intervals."
3. **Scatter chart**:
   * Values: `rate_card[mission_name]`.
   * X-axis: `rate_card[accident_rate]` (click the arrow on the field > **Average**; with
     one row per mission this is just the value).
   * Y-axis: `rate_card[share_fatal]` (Average). Format it as Percentage
     (select the column in the Data pane > Column tools > Format > Percentage).
   * Size: `rate_card[hours]`.
   * Format > X-axis > **Scale type: Log** (rates run from 1.0 to 24.5; log keeps the small
     ones apart). Axis titles: "Accidents per 100k hours (log scale)" and
     "Share of accidents that were fatal".
   * Category labels: On.
   * Tooltips well: `Accident Rate with CI (text)`, `rate_card[share_fatal_lower]`,
     `rate_card[share_fatal_upper]`, `Data Flag`, `Credibility Z`,
     `Credibility-Weighted Rate`.
   * Analytics pane: if your version offers **Error bars** for scatter, add them for X with
     `Rate Card Accident Lower` / `Upper`. If not, the tooltip carries the interval: say so
     in the subtitle.
4. **Table** visual under the chart ("Rate card"): `rate_card[mission_name]`,
   `Accident Rate with CI (text)`, `rate_card[fatal_rate]`, `rate_card[share_fatal]`,
   `rate_card[hull_loss_rate]`, `rate_card[fatalities_rate]`,
   `rate_card[z_classical_accidents]`, `rate_card[benchmark_accident_rate]`,
   `rate_card[data_flag]`. Rename the columns in the visual (double-click the field in the
   Columns well) to plain English, e.g. "Credibility benchmark (not used to price)".
   **Conditional formatting** on `data_flag`: Format > Cell elements > Background color >
   fx > Format style **Field value** > `Data Flag Colour` (light orange = thin, light
   green = adequate; the flag text stays next to the colour).

## Page 3: "Drill-down"

Goal: which defining events are most common and which are deadliest, filtered by mission,
phase or condition, down to the NTSB text.

(A decomposition tree was tried first and replaced on 2026-12-10: it opens collapsed, so
it looks empty and shows nothing in the PDF. Two bar charts show the title's two findings
directly.)

1. New page `Drill-down`.
2. Title: *"Loss of control is the most common defining event (25%); weather and
   visibility events are the deadliest (65% fatal)"* (counts from
   `mart.v_pbi_fact_accident`, 2008-2024 rate scope: 481 of 1,945; 35 of 54).
3. **Clustered bar chart** "Accidents by defining event": Y-axis
   `dim_defining_event[defining_event_name]`, X-axis `Accidents`, sorted descending, blue,
   data labels on. Tooltip `Severity %`.
4. **Clustered bar chart** "Share of accidents that were fatal, by defining event": same
   axis, X-axis `Severity %`, sorted descending, orange #F47230, labels to 1 decimal.
   Tooltips `Accidents`, `Fatal Accidents`. Format > Edit interactions: set each chart to
   **None** on the other, so clicking one bar filters the table but does not blank the
   other chart.
5. **Cards** (right column): `Accidents` and `Severity %` for the current selection.
6. **Slicers** (Dropdown, 2 x 2 under the cards): `dim_mission[mission_name]`,
   `dim_phase[phase_name]`, `dim_condition[light_group]`, `dim_condition[weather]`.
   Under them a small text box: *"Light and weather change severity only: there are no
   flight hours by night or IMC (D-019), so no rate is shown on this page."* (The rate
   measures return blank on this page by design: see `_Rate Allowed`.)
7. **Table** (the narratives): `fact_accident[ev_date]` (format yyyy-mm-dd),
   `fact_accident[ntsb_no]`, `fact_accident[acft_make]`, `fact_accident[acft_model]`,
   `fact_accident[is_fatal]`, `fact_accident[probable_cause_excerpt]`. Format > Values >
   **Text wrap** On; set column widths so the excerpt column takes the rest of the width
   (no sideways scroll bar). Clicking a bar or changing a slicer filters this table.
   Make names are NTSB's raw text (e.g. ROBINSON and ROBINSON HELICOPTER both appear).
8. Optional **check**: select Light NIGHT + Weather IMC: Severity % should read 81.5% (27
   accidents).

## Part 6. Save, export, page images

1. The project is saved as `powerbi/heli_risk.pbip` (text folders `heli_risk.Report/` and
   `heli_risk.SemanticModel/`, which git can diff). Also **File > Save as**
   `powerbi/heli_risk.pbix` for anyone who just wants to open one file.
2. **File > Export > Export to PDF** > save as `powerbi/heli_risk.pdf`.
3. Page images `docs/img/p5_pbi_overview.png`, `p5_pbi_freq_severity.png`,
   `p5_pbi_drilldown.png` are rendered from the PDF (not screenshots), so they match it exactly.
4. Every number on the PDF is checked against the mart views in PostgreSQL before anything
   is committed (2026-12-10: 39 of 39 values match: cards, validation table, rate card,
   defining-event counts and shares).
5. Commits are split by who did the work: generated report files, page images and scripts
   carry the AI co-author trailer; your own commits do not. Push with GitHub Desktop.
   The pre-commit hook blocks files over 2 MB: if the .pbix is larger, commit the .pbip
   folders and the PDF and leave the .pbix out (the .pbip opens the same report).
6. Do not publish to the Power BI service with a university account (the link dies when the
   account does); the PDF and page images are the shareable copies.

## When the data change

Rerun `python -m heli all`, open the .pbix, **Home > Refresh**. Then redo Part 5's
reconciliation numbers from the new `docs/` files before you trust the report.

## Common problems

| Symptom | Cause | Fix |
|---|---|---|
| Every mission shows the same rate | relationship from `dim_mission` missing or inactive | Manage relationships |
| Rate blank everywhere | a phase / defining event / condition slicer is set | clear it (by design) |
| Rate blank for one mission in one year | sample-size rule | use `Rolling 5-yr Rate` |
| Accidents right, hours too big | slicing by a fact column instead of the dimension | use `dim_...` fields |
| "relation mart.v_... does not exist" on refresh | pipeline stopped after `build-mart` | run `python -m heli all` |
