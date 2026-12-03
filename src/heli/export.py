"""`python -m heli export-excel`: build excel/underwriting_calculator.xlsx.

The workbook is generated with openpyxl from ONE source, `mart.v_mission_rate_card`
(sql/06_outputs/01_mission_rate_card.sql). Every number on the Results sheet is an Excel
formula over the Inputs and Rates sheets, so an underwriter can change the hours and see
the answer move. Python only writes constants (the rates) and formula text.

Sheets
  Inputs   - the operator's annual flight hours per mission (the only cells to edit)
  Results  - expected accidents, fatal accidents, hull losses and fatalities per year,
             with low / high bands (XLOOKUP per mission, SUMPRODUCT for the totals)
  WhatIf   - inputs laid out for the two desktop-only tools the user adds by hand:
             a two-way Data Table and Goal Seek (excel/build_guide.md)
  Rates    - the rate card (structured table tbl_Rates), replaced on refresh
  Notes    - assumptions, decisions (D-016, D-017, D-019, D-020) and check values

Safety: a refresh never silently destroys the user's own work. If the rates and layout
are unchanged the existing file is kept as it is (with any Data Table the user added).
If they changed and the file holds a user-made Data Table, the step stops and says why.
"""

from __future__ import annotations

import io
import re
import shutil
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo

from heli.config import REPO_ROOT

EXCEL_PATH = REPO_ROOT / "excel" / "underwriting_calculator.xlsx"

# Bump when the sheet layout or formulas change, so a refresh rewrites the file.
LAYOUT_VERSION = "1"

# Illustrative operator for the example inputs (not a real company).
EXAMPLE_HOURS = {
    "AIR_MED": 3000,
    "AIR_TOUR": 1500,
    "EXTERNAL_LOAD": 800,
    "BUSINESS_CHARTER": 500,
}

# Rates sheet: (view column, header shown in Excel, defined name, number format)
RATE_COLUMNS = [
    ("mission_key", "Mission key", "rt_Key", "@"),
    ("mission_name", "Mission", "rt_Name", "@"),
    ("accidents", "Accidents 2008-24", "rt_Accidents", "#,##0"),
    ("fatal_accidents", "Fatal accidents", "rt_FatalAccidents", "#,##0"),
    ("hours", "FAA hours 2008-24", "rt_Hours", "#,##0"),
    ("accident_rate", "Accident rate /100k h", "rt_AccRate", "0.00"),
    ("accident_lower", "Accident rate low", "rt_AccLow", "0.00"),
    ("accident_upper", "Accident rate high", "rt_AccHigh", "0.00"),
    ("fatal_rate", "Fatal rate /100k h", "rt_FatalRate", "0.00"),
    ("fatal_lower", "Fatal rate low", "rt_FatalLow", "0.00"),
    ("fatal_upper", "Fatal rate high", "rt_FatalHigh", "0.00"),
    ("hull_loss_rate", "Hull-loss rate /100k h", "rt_HullRate", "0.00"),
    ("hull_loss_lower", "Hull-loss low", "rt_HullLow", "0.00"),
    ("hull_loss_upper", "Hull-loss high", "rt_HullHigh", "0.00"),
    ("fatalities_rate", "Fatalities /100k h", "rt_DeathRate", "0.00"),
    ("fatalities_lower", "Fatalities low", "rt_DeathLow", "0.00"),
    ("fatalities_upper", "Fatalities high", "rt_DeathHigh", "0.00"),
    ("share_fatal", "P(fatal | accident)", "rt_ShareFatal", "0.0%"),
    ("z_classical_accidents", "Z classical (accidents)", "rt_Z", "0.00"),
    ("benchmark_accident_rate", "Credibility benchmark /100k h", "rt_Benchmark", "0.00"),
    ("data_flag", "Data flag", "rt_Flag", "@"),
]

# --------------------------------------------------------------------------- styles

FONT = "Arial"
F_BODY = Font(name=FONT, size=10)
F_BOLD = Font(name=FONT, size=10, bold=True)
F_TITLE = Font(name=FONT, size=14, bold=True)
F_NOTE = Font(name=FONT, size=9, italic=True, color="666666")
F_INPUT = Font(name=FONT, size=10, color="0000FF")  # blue = typed input
F_LINK = Font(name=FONT, size=10, color="008000")  # green = taken from another sheet
FILL_INPUT = PatternFill("solid", fgColor="FFFF00")  # yellow = cell to edit
FILL_HEAD = PatternFill("solid", fgColor="DDE7F5")
FILL_THIN = PatternFill("solid", fgColor="FCE4D6")
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)


def _style(cell, font=F_BODY, fmt=None, fill=None, bold=False):
    cell.font = F_BOLD if bold else font
    if fmt:
        cell.number_format = fmt
    if fill:
        cell.fill = fill
    return cell


def _name(wb: Workbook, name: str, sheet: str, ref: str) -> None:
    """Workbook-level defined name, e.g. in_Hours -> Inputs!$C$7:$C$16."""
    wb.defined_names[name] = DefinedName(name, attr_text=f"{sheet}!{ref}")


def _widths(ws, widths: dict[str, float]) -> None:
    for col, w in widths.items():
        ws.column_dimensions[col].width = w


# --------------------------------------------------------------------------- data


def read_rate_card(engine=None) -> pd.DataFrame:
    """The rate card, one row per mission in report order."""
    if engine is None:
        from heli.db import get_engine

        engine = get_engine()
    return pd.read_sql("SELECT * FROM mart.v_mission_rate_card ORDER BY sort_order", engine)


@dataclass
class Layout:
    """Row positions shared by the sheets (one mission per row)."""

    n: int  # number of missions
    rates_head: int = 4  # header row of tbl_Rates
    inputs_head: int = 7  # header row of tbl_Inputs
    results_head: int = 15  # header row of the Results mission table

    @property
    def rates_first(self) -> int:
        return self.rates_head + 1

    @property
    def rates_last(self) -> int:
        return self.rates_head + self.n

    @property
    def inputs_first(self) -> int:
        return self.inputs_head + 1

    @property
    def inputs_last(self) -> int:
        return self.inputs_head + self.n

    @property
    def results_first(self) -> int:
        return self.results_head + 1

    @property
    def results_last(self) -> int:
        return self.results_head + self.n

    @property
    def results_total(self) -> int:
        return self.results_last + 1


# --------------------------------------------------------------------------- sheets


def _rates_sheet(wb: Workbook, card: pd.DataFrame, lay: Layout) -> None:
    ws = wb.create_sheet("Rates")
    period = str(card["period"].iloc[0])
    _style(ws["A1"], F_TITLE).value = "Rate card: U.S. civil helicopters, by mission"
    ws["A2"].value = (
        f"Period {period}. Rates per 100,000 flight hours; low / high = 95% interval "
        "(exact Poisson + FAA survey error on hours, Monte Carlo). Source: "
        "mart.v_mission_rate_card. Do not edit: replaced by `python -m heli export-excel`."
    )
    _style(ws["A2"], F_NOTE)
    ws["A3"].value = f"Layout version {LAYOUT_VERSION}"
    _style(ws["A3"], F_NOTE)

    for j, (_, header, _, _) in enumerate(RATE_COLUMNS, start=1):
        c = ws.cell(row=lay.rates_head, column=j, value=header)
        _style(c, bold=True, fill=FILL_HEAD)
        c.alignment = Alignment(wrap_text=True, vertical="top")
    for i, row in enumerate(card.itertuples(index=False), start=lay.rates_first):
        for j, (col, _, _, fmt) in enumerate(RATE_COLUMNS, start=1):
            value = getattr(row, col)
            value = value.item() if hasattr(value, "item") else value
            if isinstance(value, float):
                value = round(value, 10)  # stable text in the file across reruns
            _style(ws.cell(row=i, column=j, value=value), fmt=fmt)

    last_col = get_column_letter(len(RATE_COLUMNS))
    table = Table(displayName="tbl_Rates", ref=f"A{lay.rates_head}:{last_col}{lay.rates_last}")
    table.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
    ws.add_table(table)
    for j, (_, _, name, _) in enumerate(RATE_COLUMNS, start=1):
        col = get_column_letter(j)
        _name(wb, name, "Rates", f"${col}${lay.rates_first}:${col}${lay.rates_last}")
    ws.row_dimensions[lay.rates_head].height = 40
    _widths(ws, {"A": 20, "B": 18} | {get_column_letter(j): 12 for j in range(3, 21)})
    ws.column_dimensions[last_col].width = 40
    ws.freeze_panes = ws.cell(row=lay.rates_first, column=3)


def _inputs_sheet(wb: Workbook, card: pd.DataFrame, lay: Layout) -> None:
    ws = wb.active
    ws.title = "Inputs"
    _style(ws["A1"], F_TITLE).value = "Helicopter underwriting calculator: inputs"
    ws["A2"].value = "Edit only the YELLOW cells (blue text). Everything else is calculated."
    _style(ws["A2"], F_BOLD)
    ws["A3"].value = (
        "Example values below are an illustrative mixed operator, not a real company. "
        "Replace them with the applicant's expected annual flight hours per mission."
    )
    _style(ws["A3"], F_NOTE)
    _style(ws["A5"], bold=True).value = "Operator name"
    _style(ws["B5"], F_INPUT, fill=FILL_INPUT).value = "Example operator"
    _name(wb, "in_Operator", "Inputs", "$B$5")

    for j, header in enumerate(("Mission key", "Mission", "Annual flight hours"), start=1):
        _style(ws.cell(row=lay.inputs_head, column=j, value=header), bold=True, fill=FILL_HEAD)
    for i, row in enumerate(card.itertuples(index=False), start=lay.inputs_first):
        _style(ws.cell(row=i, column=1, value=row.mission_key))
        _style(ws.cell(row=i, column=2, value=row.mission_name))
        hours = ws.cell(row=i, column=3, value=EXAMPLE_HOURS.get(row.mission_key, 0))
        _style(hours, F_INPUT, fmt="#,##0", fill=FILL_INPUT)
        hours.border = BOX
        if row.mission_key == "AIR_MED":
            _name(wb, "in_AirMedHours", "Inputs", f"$C${i}")  # Goal Seek changes this cell

    table = Table(displayName="tbl_Inputs", ref=f"A{lay.inputs_head}:C{lay.inputs_last}")
    table.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=False)
    ws.add_table(table)
    _name(wb, "in_MissionKey", "Inputs", f"$A${lay.inputs_first}:$A${lay.inputs_last}")
    _name(wb, "in_Hours", "Inputs", f"$C${lay.inputs_first}:$C${lay.inputs_last}")

    dv = DataValidation(
        type="decimal",
        operator="between",
        formula1="0",
        formula2="200000",
        allow_blank=True,
        showErrorMessage=True,
        errorTitle="Annual flight hours",
        error="Enter hours per year between 0 and 200,000 (no text, no negatives).",
        showInputMessage=True,
        promptTitle="Annual flight hours",
        prompt="Expected flight hours per year in this mission. 0 if not flown.",
    )
    ws.add_data_validation(dv)
    dv.add(f"C{lay.inputs_first}:C{lay.inputs_last}")

    tot = lay.inputs_last + 1
    _style(ws.cell(row=tot, column=2, value="Total hours"), bold=True)
    c = ws.cell(row=tot, column=3, value="=SUM(in_Hours)")
    _style(c, fmt="#,##0", bold=True)
    _name(wb, "in_TotalHours", "Inputs", f"$C${tot}")
    note = tot + 2
    ws.cell(row=note, column=1).value = (
        "Night flying and IMC are NOT inputs: public data give no night or IMC flight hours, "
        "so they change severity only (see Notes, D-019). Ask about them on the application."
    )
    _style(ws.cell(row=note, column=1), F_NOTE)
    _widths(ws, {"A": 20, "B": 20, "C": 20})
    ws.freeze_panes = ws.cell(row=lay.inputs_first, column=1)


# Results mission table: (header, formula template, number format); {r} = row,
# {ir} = matching Inputs row. Expected count = hours x rate / 100,000.
def _lookup(name: str, r: int) -> str:
    return f'_xlfn.XLOOKUP($A{r},rt_Key,{name},"not found")'


RESULT_COLUMNS = [
    ("Mission key", "=Inputs!A{ir}", "@"),
    ("Mission", "=Inputs!B{ir}", "@"),
    ("Hours / year", "=Inputs!C{ir}", "#,##0"),
    ("Accident rate /100k h", "={acc}", "0.00"),
    ("Expected accidents", "=$C{r}*D{r}/100000", "0.000"),
    ("low", "=$C{r}*{acc_lo}/100000", "0.000"),
    ("high", "=$C{r}*{acc_hi}/100000", "0.000"),
    ("Expected fatal accidents", "=$C{r}*{fat}/100000", "0.000"),
    ("low", "=$C{r}*{fat_lo}/100000", "0.000"),
    ("high", "=$C{r}*{fat_hi}/100000", "0.000"),
    ("Expected hull losses", "=$C{r}*{hull}/100000", "0.000"),
    ("low", "=$C{r}*{hull_lo}/100000", "0.000"),
    ("high", "=$C{r}*{hull_hi}/100000", "0.000"),
    ("Expected fatalities onboard", "=$C{r}*{death}/100000", "0.000"),
    ("low", "=$C{r}*{death_lo}/100000", "0.000"),
    ("high", "=$C{r}*{death_hi}/100000", "0.000"),
    ("Benchmark: credibility-weighted accidents", "=$C{r}*{bench}/100000", "0.000"),
    ("Data flag", "={flag}", "@"),
]
LOOKUPS = {
    "acc": "rt_AccRate",
    "acc_lo": "rt_AccLow",
    "acc_hi": "rt_AccHigh",
    "fat": "rt_FatalRate",
    "fat_lo": "rt_FatalLow",
    "fat_hi": "rt_FatalHigh",
    "hull": "rt_HullRate",
    "hull_lo": "rt_HullLow",
    "hull_hi": "rt_HullHigh",
    "death": "rt_DeathRate",
    "death_lo": "rt_DeathLow",
    "death_hi": "rt_DeathHigh",
    "bench": "rt_Benchmark",
    "flag": "rt_Flag",
}


def _results_sheet(wb: Workbook, lay: Layout) -> None:
    ws = wb.create_sheet("Results")
    _style(ws["A1"], F_TITLE).value = "Expected losses per year for this operator"
    ws["A2"].value = '="Operator: "&in_Operator&"   |   Total hours: "&TEXT(in_TotalHours,"#,##0")'
    _style(ws["A2"], F_BOLD)
    ws["A3"].value = (
        "Expected count = annual hours x rate per 100,000 h. low / high use each mission's "
        "95% interval; totals add the mission bounds, which is wider than a true 95% interval "
        "for the total (conservative). Read the Notes sheet before quoting a number."
    )
    _style(ws["A3"], F_NOTE)

    first, last = lay.results_first, lay.results_last
    hours = f"$C${first}:$C${last}"

    def col_range(letter: str) -> str:
        return f"${letter}${first}:${letter}${last}"

    # headline block: SUMPRODUCT of hours x looked-up rate column (the same total as the
    # SUM row below, computed a second way as a built-in cross-check)
    head = [
        ("Expected accidents per year", f"=SUMPRODUCT({hours},{col_range('D')})/100000", "0.000"),
        ("One accident every ... years", '=IF(B5>0,1/B5,"-")', "0.0"),
        ("P(at least one accident in a year)", "=1-EXP(-B5)", "0.0%"),
        ("Expected fatal accidents per year", f"=SUM({col_range('H')})", "0.000"),
        ("P(at least one fatal accident in a year)", "=1-EXP(-B8)", "0.0%"),
        ("Expected hull losses per year", f"=SUM({col_range('K')})", "0.000"),
        ("Expected fatalities onboard per year", f"=SUM({col_range('N')})", "0.000"),
        ("Cross-check: SUMPRODUCT total = SUM total", f"=ROUND(B5-E{lay.results_total},9)=0", "@"),
    ]
    for k, (label, formula, fmt) in enumerate(head, start=5):
        _style(ws.cell(row=k, column=1, value=label), bold=True)
        _style(ws.cell(row=k, column=2, value=formula), fmt=fmt, bold=True)
    _name(wb, "res_TotalAccidents", "Results", "$B$5")
    _name(wb, "res_TotalFatal", "Results", "$B$8")
    ws.cell(
        row=13, column=1
    ).value = "P(at least one) assumes accidents arrive as a Poisson process: 1 - exp(-expected)."
    _style(ws.cell(row=13, column=1), F_NOTE)

    for j, (header, _, _) in enumerate(RESULT_COLUMNS, start=1):
        c = ws.cell(row=lay.results_head, column=j, value=header)
        _style(c, bold=True, fill=FILL_HEAD)
        c.alignment = Alignment(wrap_text=True, vertical="top")
    for k in range(lay.n):
        r, ir = first + k, lay.inputs_first + k
        subs = {key: _lookup(name, r) for key, name in LOOKUPS.items()}
        for j, (_, template, fmt) in enumerate(RESULT_COLUMNS, start=1):
            font = F_LINK if template.startswith("=Inputs!") else F_BODY
            formula = template.format(r=r, ir=ir, **subs)
            _style(ws.cell(row=r, column=j, value=formula), font, fmt=fmt)

    tr = lay.results_total
    _style(ws.cell(row=tr, column=2, value="Total"), bold=True)
    for j in [3, *range(5, 18)]:
        col = get_column_letter(j)
        fmt = "#,##0" if j == 3 else "0.000"
        _style(
            ws.cell(row=tr, column=j, value=f"=SUM({col}{first}:{col}{last})"), fmt=fmt, bold=True
        )
    ws.cell(row=tr, column=4, value="(sum of bands)")
    _style(ws.cell(row=tr, column=4), F_NOTE)

    # highlight missions with thin data and hours > 0
    ws.conditional_formatting.add(
        f"A{first}:R{last}",
        FormulaRule(formula=[f'AND($C{first}>0,LEFT($R{first},4)="Thin")'], fill=FILL_THIN),
    )
    ws.cell(row=tr + 2, column=1).value = (
        "Orange rows: the mission is flown and its data are thin (< 271 accidents): "
        "quote the low-high band, not only the expected value."
    )
    _style(ws.cell(row=tr + 2, column=1), F_NOTE)
    ws.row_dimensions[lay.results_head].height = 54
    _widths(ws, {"A": 40, "B": 18} | {get_column_letter(j): 11 for j in range(3, 18)})
    ws.column_dimensions["R"].width = 40
    ws.freeze_panes = ws.cell(row=first, column=3)


def _whatif_sheet(wb: Workbook) -> None:
    ws = wb.create_sheet("WhatIf")
    _style(ws["A1"], F_TITLE).value = "What-if: Data Table and Goal Seek (desktop Excel)"
    ws["A2"].value = (
        "The grey grid and the Goal Seek check are prepared here; the Data Table itself is "
        "created by hand in desktop Excel (excel/build_guide.md). Excel for the web cannot."
    )
    _style(ws["A2"], F_NOTE)

    # --- 1. two-way Data Table: total hours x share of the high-risk mission
    _style(ws["A4"], bold=True).value = "1. Mix model (inputs for the Data Table)"
    rows = [
        ("Total flight hours per year", 5000, "#,##0", "wi_TotalHours"),
        ("Share of hours in the high-risk mission", 0.2, "0%", "wi_HighShare"),
        ("High-risk mission (key)", "EXTERNAL_LOAD", "@", "wi_HighMission"),
        ("Rest of the hours flown as (key)", "BUSINESS_CHARTER", "@", "wi_BaseMission"),
    ]
    for k, (label, value, fmt, name) in enumerate(rows, start=5):
        _style(ws.cell(row=k, column=1, value=label))
        c = _style(ws.cell(row=k, column=2, value=value), F_INPUT, fmt=fmt, fill=FILL_INPUT)
        c.border = BOX
        _name(wb, name, "WhatIf", f"$B${k}")
    dv = DataValidation(type="list", formula1="rt_Key", allow_blank=False)
    ws.add_data_validation(dv)
    dv.add("B7:B8")
    share = DataValidation(type="decimal", operator="between", formula1="0", formula2="1")
    share.error = "Enter a share between 0% and 100%."
    ws.add_data_validation(share)
    share.add("B6")

    _style(ws["A10"], bold=True).value = "Expected fatal accidents per year (mix model)"
    ws["B10"].value = (
        "=wi_TotalHours*(wi_HighShare*"
        '_xlfn.XLOOKUP(wi_HighMission,rt_Key,rt_FatalRate,"not found")'
        "+(1-wi_HighShare)*"
        '_xlfn.XLOOKUP(wi_BaseMission,rt_Key,rt_FatalRate,"not found"))/100000'
    )
    _style(ws["B10"], fmt="0.000", bold=True)
    _name(wb, "wi_ExpectedFatal", "WhatIf", "$B$10")

    _style(ws["A12"], bold=True).value = (
        "Data Table grid: rows = total hours, columns = high-risk share. "
        "Select D14:K21, then Data > What-If Analysis > Data Table."
    )
    grey = PatternFill("solid", fgColor="EDEDED")
    corner = _style(ws["D14"], fmt="0.000", fill=grey, bold=True)
    corner.value = "=wi_ExpectedFatal"
    corner.comment = Comment("Corner cell: the formula the Data Table recalculates.", "heli")
    for j, s in enumerate((0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6), start=5):
        _style(ws.cell(row=14, column=j, value=s), F_INPUT, fmt="0%", fill=grey, bold=True)
    for i, h in enumerate((1000, 2500, 5000, 7500, 10000, 15000, 20000), start=15):
        _style(ws.cell(row=i, column=4, value=h), F_INPUT, fmt="#,##0", fill=grey, bold=True)
    for i in range(15, 22):
        for j in range(5, 12):
            _style(ws.cell(row=i, column=j), fmt="0.000").border = BOX
    _style(ws["D13"], F_NOTE).value = "hours \\ share"

    # --- 2. Goal Seek: air-medical hours that reach a target expected fatal count
    _style(ws["A24"], bold=True).value = "2. Goal Seek: how many air-medical hours until ..."
    _style(ws["A25"]).value = "Target expected fatal accidents per year"
    c = _style(ws["B25"], F_INPUT, fmt="0.000", fill=FILL_INPUT, bold=False)
    c.value = 0.05
    c.border = BOX
    _name(wb, "gs_Target", "WhatIf", "$B$25")
    _style(ws["A26"]).value = "Current expected fatal accidents (Results)"
    _style(ws["B26"], F_LINK, fmt="0.000").value = "=res_TotalFatal"
    _style(ws["A27"]).value = "Air-medical fatal rate /100k h"
    ws["B27"].value = '=_xlfn.XLOOKUP("AIR_MED",rt_Key,rt_FatalRate,"not found")'
    _style(ws["B27"], fmt="0.000")
    _style(ws["A28"]).value = "Check: Goal Seek should land on this many air-medical hours"
    ws["B28"].value = (
        '=IF(gs_Target<res_TotalFatal-in_AirMedHours*B27/100000,"target below other missions",'
        "(gs_Target-(res_TotalFatal-in_AirMedHours*B27/100000))/B27*100000)"
    )
    _style(ws["B28"], fmt="#,##0", bold=True)
    ws["A29"].value = (
        "Goal Seek: Set cell = Results!B8, To value = the target in B25, By changing cell = "
        "the AIR_MED hours on Inputs. B28 is the algebra answer, to check Goal Seek against."
    )
    _style(ws["A29"], F_NOTE)
    _widths(
        ws, {"A": 52, "B": 18, "C": 3, "D": 14} | {get_column_letter(j): 9 for j in range(5, 12)}
    )


def _notes_sheet(wb: Workbook, card: pd.DataFrame) -> None:
    ws = wb.create_sheet("Notes")
    _style(ws["A1"], F_TITLE).value = "Notes, assumptions and limits"
    check = _check_values(card)
    lines = [
        ("What this is", ""),
        (
            "",
            "Expected accidents, fatal accidents, hull losses and onboard fatalities per year "
            "for an operator's flight-hour mix, from U.S. NTSB accidents and FAA survey flight "
            f"hours, {card['period'].iloc[0]}, U.S. civil helicopters (public-use and "
            "experimental excluded).",
        ),
        ("Which rate is used (D-016)", ""),
        (
            "",
            "Each mission's OWN rate and its 95% interval. The missions differ far more than "
            "chance allows (Phase 3 likelihood-ratio test), so pulling every rate toward the "
            "average would over-price safe missions and under-price personal flying.",
        ),
        (
            "",
            "Z (classical limited-fluctuation credibility, 90% / +-5%) and the credibility-"
            "weighted rate are shown on Rates and Results only as a benchmark, never to price.",
        ),
        ("Data flag (D-020)", ""),
        (
            "",
            "'Adequate' = at least 271 accidents (full credibility at +-10% / 90%). "
            "'Thin' = fewer: quote the low-high band, not only the expected value. "
            "Fatal-accident counts are thin for every mission (13 to 78).",
        ),
        ("Hull and liability measures (D-017)", ""),
        (
            "",
            "Hull loss = helicopters destroyed per 100k h. Fatalities = people killed onboard "
            "per 100k h; its interval allows for several deaths in one accident. Counts, "
            "not costs: a destroyed trainer and a destroyed twin-turbine weigh the same. "
            "Ground casualties are not included.",
        ),
        ("Night and IMC (D-019)", ""),
        (
            "",
            "Night flying and instrument weather (IMC) are severity factors only. Given an "
            "accident, IMC multiplies the odds of a fatality by about 7.8 and night by about "
            "2.1 (docs/severity_results.md), but the FAA survey publishes no night or IMC "
            "hours, so no accident rate per night or IMC hour exists. Ask about them on the "
            "application and apply them as underwriting judgement; this calculator does not.",
        ),
        ("Low / high bands", ""),
        (
            "",
            "Per mission: the 95% interval (exact Poisson + FAA survey error, 10,000 Monte "
            "Carlo draws). Totals add the mission bounds, which assumes all missions are "
            "high together: wider than a true 95% interval for the total, i.e. conservative.",
        ),
        ("Limits", ""),
        (
            "",
            "Exposure is a survey estimate. NTSB accidents are not all insurance claims. "
            "Associations are not causes. U.S. results may not transfer to other countries. "
            "The NTSB-to-FAA mission mapping is a documented judgement "
            "(reference/mission_crosswalk.csv). Past rates; no trend adjustment.",
        ),
        ("How to refresh", ""),
        (
            "",
            "python -m heli analysis, then python -m heli export-excel. If the rates did not "
            "change, the file you have (with your Data Table) is kept untouched.",
        ),
        ("Check values (computed in Python for the example inputs)", ""),
        ("", f"Expected accidents per year = {check['accidents']:.4f}"),
        ("", f"Expected fatal accidents per year = {check['fatal']:.4f}"),
        ("", f"Expected hull losses per year = {check['hull']:.4f}"),
        ("", f"Expected fatalities onboard per year = {check['deaths']:.4f}"),
        (
            "",
            "If Results shows other numbers with the example hours, a formula is broken.",
        ),
        ("Sources", ""),
        (
            "",
            "NTSB aviation accident database (avall.mdb, data.ntsb.gov/avdata); FAA General "
            "Aviation and Part 135 Activity Survey, CY2008-CY2024, Chapter 3. Generated by "
            "`python -m heli export-excel` from mart.v_mission_rate_card.",
        ),
    ]
    for k, (head, text) in enumerate(lines, start=3):
        if head:
            _style(ws.cell(row=k, column=1, value=head), bold=True)
        if text:
            c = _style(ws.cell(row=k, column=1, value=text))
            c.alignment = Alignment(wrap_text=True, vertical="top")
            ws.row_dimensions[k].height = 15 * max(1, len(text) // 110 + 1)
    ws.column_dimensions["A"].width = 120


def _check_values(card: pd.DataFrame) -> dict[str, float]:
    """Expected annual counts for EXAMPLE_HOURS, computed in Python (the Excel check)."""
    hours = card["mission_key"].map(EXAMPLE_HOURS).fillna(0)
    return {
        "accidents": float((hours * card["accident_rate"]).sum() / 1e5),
        "fatal": float((hours * card["fatal_rate"]).sum() / 1e5),
        "hull": float((hours * card["hull_loss_rate"]).sum() / 1e5),
        "deaths": float((hours * card["fatalities_rate"]).sum() / 1e5),
    }


# --------------------------------------------------------------------------- build + save

FIXED_TIME = datetime(2024, 12, 31, 0, 0, 0)


def build_workbook(card: pd.DataFrame) -> Workbook:
    lay = Layout(n=len(card))
    wb = Workbook()
    _inputs_sheet(wb, card, lay)
    _results_sheet(wb, lay)
    _whatif_sheet(wb)
    _rates_sheet(wb, card, lay)
    _notes_sheet(wb, card)
    wb.properties.creator = "heli-risk-segmentation"
    wb.properties.created = FIXED_TIME
    wb.properties.modified = FIXED_TIME
    return wb


def workbook_bytes(wb: Workbook) -> bytes:
    """Save, then re-zip with fixed timestamps so identical content gives identical bytes."""
    raw = io.BytesIO()
    wb.save(raw)
    out = io.BytesIO()
    with zipfile.ZipFile(raw) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            info = zipfile.ZipInfo(item.filename, date_time=FIXED_TIME.timetuple()[:6])
            info.compress_type = zipfile.ZIP_DEFLATED
            content = src.read(item.filename)
            if item.filename == "docProps/core.xml":
                # openpyxl stamps "modified" with the clock on save; pin it
                content = re.sub(
                    rb"(<dcterms:modified[^>]*>)[^<]*(<)",
                    rb"\g<1>" + FIXED_TIME.strftime("%Y-%m-%dT%H:%M:%SZ").encode() + rb"\g<2>",
                    content,
                )
            dst.writestr(info, content)
    return out.getvalue()


def rates_signature(path_or_bytes) -> list[list]:
    """The Rates sheet's table + layout version, for 'did anything change?'."""
    src = io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, bytes) else path_or_bytes
    ws = load_workbook(src)["Rates"]
    return [[c.value for c in row] for row in ws.iter_rows(min_row=3)]


def has_user_data_table(path: Path) -> bool:
    """True if a sheet holds an Excel Data Table (made by hand in desktop Excel)."""
    with zipfile.ZipFile(path) as z:
        return any(
            b't="dataTable"' in z.read(n)
            for n in z.namelist()
            if n.startswith("xl/worksheets/sheet")
        )


def run(path: Path = EXCEL_PATH, card: pd.DataFrame | None = None) -> int:
    card = read_rate_card() if card is None else card
    data = workbook_bytes(build_workbook(card))
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if rates_signature(path) == rates_signature(data):
            print(f"export-excel: rates and layout unchanged - kept {path.name} as it is.")
            return 0
        if has_user_data_table(path):
            print(
                "export-excel: STOPPED. The rates changed, but your workbook holds a Data "
                "Table you built by hand, which a rewrite would remove.\n"
                f"  Rename {path.name} (e.g. add _old), run export-excel again, then redo the "
                "Data Table (excel/build_guide.md, Part 2)."
            )
            return 1
        backup = path.with_name(path.stem + ".previous.xlsx")
        shutil.copyfile(path, backup)
        print(f"  previous file copied to {backup.name} (gitignored)")
    path.write_bytes(data)
    check = _check_values(card)
    print(
        f"export-excel: wrote {path.name} ({len(card)} missions). "
        f"Check (example inputs): {check['accidents']:.4f} accidents, "
        f"{check['fatal']:.4f} fatal accidents per year."
    )
    return 0
