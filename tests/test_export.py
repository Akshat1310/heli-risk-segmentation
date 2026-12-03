"""Phase 5 tests: the Excel underwriting calculator and the output views.

No Excel or LibreOffice is needed: a tiny evaluator below computes the Results formulas
from the workbook itself (cell references, defined names, XLOOKUP, SUM, SUMPRODUCT), so a
wrong row, a wrong column or a wrong defined name fails a test."""

import math
import re
import zipfile

import pandas as pd
import pytest
from openpyxl import load_workbook

from heli import export, sqlrun

# --------------------------------------------------------------------------- toy rate card


def toy_card() -> pd.DataFrame:
    """Three missions with simple, known rates (per 100k h)."""
    rows = []
    for k, (key, rate) in enumerate((("AIR_MED", 2.0), ("AIR_TOUR", 4.0), ("PERSONAL", 20.0))):
        rows.append(
            {
                "sort_order": k + 1,
                "mission_key": key,
                "mission_name": key.title(),
                "period": "2008-2024 (excl. 2011)",
                "accidents": 100 * (k + 1),
                "fatal_accidents": 10 * (k + 1),
                "hours": 1e6,
                "accident_rate": rate,
                "accident_lower": rate * 0.8,
                "accident_upper": rate * 1.25,
                "fatal_rate": rate / 4,
                "fatal_lower": rate / 5,
                "fatal_upper": rate / 3,
                "hull_loss_rate": rate / 10,
                "hull_loss_lower": rate / 12,
                "hull_loss_upper": rate / 8,
                "fatalities_rate": rate / 2,
                "fatalities_lower": rate / 3,
                "fatalities_upper": rate,
                "share_fatal": 0.25,
                "z_classical_accidents": 0.5,
                "benchmark_accident_rate": 3.0,
                "data_flag": "Thin: use the interval, not only the rate",
            }
        )
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def wb_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("xl") / "calc.xlsx"
    assert export.run(path=path, card=toy_card()) == 0
    return path


# --------------------------------------------------------------------------- evaluator


class Evaluator:
    """Evaluates the small set of Excel formulas this workbook uses."""

    def __init__(self, path):
        self.wb = load_workbook(path)
        self.names = {n: d.attr_text for n, d in self.wb.defined_names.items()}

    def _cells(self, sheet: str, ref: str) -> list:
        ref = ref.replace("$", "")
        ws = self.wb[sheet]
        if ":" in ref:
            return [self.value(sheet, c.coordinate) for row in ws[ref] for c in row]
        return [self.value(sheet, ref)]

    def _name(self, name: str) -> list:
        sheet, ref = self.names[name].split("!")
        return self._cells(sheet, ref)

    def value(self, sheet: str, coord: str):
        v = self.wb[sheet][coord.replace("$", "")].value
        if isinstance(v, str) and v.startswith("="):
            return self.formula(sheet, v[1:])
        return 0 if v is None else v

    def formula(self, sheet: str, f: str):
        def xlookup(m):
            key = self.formula(sheet, m.group(1))
            keys, vals = self._name(m.group(2)), self._name(m.group(3))
            return repr(vals[keys.index(key)])

        f = re.sub(r'_xlfn\.XLOOKUP\(([^,]+),(\w+),(\w+),"not found"\)', xlookup, f)

        def agg(m):
            ranges = m.group(2).split(",")
            cols = [self._cells(sheet, r) for r in ranges]
            if m.group(1) == "SUM":
                return repr(sum(cols[0]))
            return repr(sum(math.prod(x) for x in zip(*cols, strict=True)))

        f = re.sub(r"(SUMPRODUCT|SUM)\(([^()]+)\)", agg, f)
        f = re.sub(
            r"(\w+)!(\$?[A-Z]+\$?\d+)",
            lambda m: repr(self.value(m.group(1), m.group(2))),
            f,
        )
        f = re.sub(
            r"\$?\b([A-Z]{1,2})\$?(\d+)\b", lambda m: repr(self.value(sheet, m[1] + m[2])), f
        )
        f = re.sub(
            r"\b([a-z]{2,3}_\w+)\b",
            lambda m: repr(self._name(m.group(1))[0]) if m.group(1) in self.names else m.group(1),
            f,
        )
        return eval(f.replace("EXP", "math.exp"), {"math": math})  # noqa: S307 (test only)


# --------------------------------------------------------------------------- structure


def test_sheets_tables_and_names(wb_path):
    wb = load_workbook(wb_path)
    assert wb.sheetnames == ["Inputs", "Results", "WhatIf", "Rates", "Notes"]
    assert "tbl_Rates" in wb["Rates"].tables and "tbl_Inputs" in wb["Inputs"].tables
    for _, header, name, _ in export.RATE_COLUMNS:
        sheet, ref = wb.defined_names[name].attr_text.split("!")
        first = ref.split(":")[0].replace("$", "")
        col = re.match(r"[A-Z]+", first).group(0)
        # the defined name must point at the column whose header it claims
        assert wb[sheet][f"{col}{export.Layout(3).rates_head}"].value == header
    assert wb["Inputs"].data_validations.dataValidation, "hours need data validation"


def test_results_formulas_use_xlookup_and_sumproduct(wb_path):
    ws = load_workbook(wb_path)["Results"]
    text = " ".join(str(c.value) for row in ws.iter_rows() for c in row if c.value)
    assert "_xlfn.XLOOKUP(" in text and "SUMPRODUCT(" in text


# --------------------------------------------------------------------------- numbers


def test_results_equal_python_check_values(wb_path):
    """The Excel formulas, evaluated, give exactly hours x rate / 100k."""
    ev = Evaluator(wb_path)
    check = export._check_values(toy_card())
    assert ev.value("Results", "B5") == pytest.approx(check["accidents"])
    assert ev.value("Results", "B8") == pytest.approx(check["fatal"])
    assert ev.value("Results", "B10") == pytest.approx(check["hull"])
    assert ev.value("Results", "B11") == pytest.approx(check["deaths"])
    # by hand: 3000 h AIR_MED at 2.0 + 1500 h AIR_TOUR at 4.0 -> 0.06 + 0.06
    assert check["accidents"] == pytest.approx(0.12)


def test_bands_bracket_expected_values(wb_path):
    ev = Evaluator(wb_path)
    lay = export.Layout(3)
    for r in range(lay.results_first, lay.results_total + 1):
        for mid, lo, hi in (("E", "F", "G"), ("H", "I", "J"), ("K", "L", "M"), ("N", "O", "P")):
            e, low, high = (ev.value("Results", f"{c}{r}") for c in (mid, lo, hi))
            assert low <= e <= high


def test_whatif_mix_model_and_goal_seek_check(wb_path):
    ev = Evaluator(wb_path)
    card = toy_card().set_index("mission_key")
    # 5000 h, 20% EXTERNAL_LOAD is not in the toy card -> point both at toy missions
    wb = ev.wb
    wb["WhatIf"]["B7"] = "PERSONAL"
    wb["WhatIf"]["B8"] = "AIR_TOUR"
    expected = 5000 * (
        0.2 * card.at["PERSONAL", "fatal_rate"] + 0.8 * card.at["AIR_TOUR", "fatal_rate"]
    )
    assert ev.value("WhatIf", "B10") == pytest.approx(expected / 1e5)
    assert ev.value("WhatIf", "D14") == pytest.approx(expected / 1e5)
    # Goal Seek check: air-med hours that make total expected fatal = target
    target = 0.05
    others = ev.value("Results", "B8") - 3000 * card.at["AIR_MED", "fatal_rate"] / 1e5
    want = (target - others) / card.at["AIR_MED", "fatal_rate"] * 1e5
    b28 = wb["WhatIf"]["B28"].value
    wb["WhatIf"]["B28"].value = "=" + b28.split(",", 2)[2][:-1]  # keep the IF's else-branch
    assert ev.value("WhatIf", "B28") == pytest.approx(want)


# --------------------------------------------------------------------------- refresh safety


def test_build_is_byte_reproducible():
    card = toy_card()
    a = export.workbook_bytes(export.build_workbook(card))
    b = export.workbook_bytes(export.build_workbook(card))
    assert a == b


def test_refresh_keeps_user_edits_when_rates_unchanged(tmp_path):
    path = tmp_path / "calc.xlsx"
    export.run(path=path, card=toy_card())
    wb = load_workbook(path)
    wb["Inputs"]["C8"] = 1234  # the user types new hours and saves
    wb.save(path)
    before = path.read_bytes()
    assert export.run(path=path, card=toy_card()) == 0
    assert path.read_bytes() == before


def _add_fake_data_table(path):
    """Mimic desktop Excel's Data Table marker in a sheet's XML."""
    tmp = path.with_suffix(".tmp")
    with zipfile.ZipFile(path) as src, zipfile.ZipFile(tmp, "w") as dst:
        for item in src.infolist():
            data = src.read(item.filename)
            if item.filename == "xl/worksheets/sheet3.xml":
                data = data.replace(b"</worksheet>", b'<!-- t="dataTable" --></worksheet>')
            dst.writestr(item, data)
    tmp.replace(path)


def test_refresh_refuses_to_destroy_a_user_data_table(tmp_path):
    path = tmp_path / "calc.xlsx"
    export.run(path=path, card=toy_card())
    _add_fake_data_table(path)
    changed = toy_card().assign(accident_rate=lambda d: d.accident_rate * 1.1)
    assert export.run(path=path, card=changed) == 1


def test_refresh_rewrites_and_backs_up_when_rates_change(tmp_path):
    path = tmp_path / "calc.xlsx"
    export.run(path=path, card=toy_card())
    changed = toy_card().assign(accident_rate=lambda d: d.accident_rate * 1.1)
    assert export.run(path=path, card=changed) == 0
    assert (tmp_path / "calc.previous.xlsx").exists()
    assert export.rates_signature(path) != export.rates_signature(tmp_path / "calc.previous.xlsx")


# --------------------------------------------------------------------------- SQL files


def test_output_views_are_listed_and_idempotent():
    names = sqlrun.output_view_names()
    assert "mart.v_mission_rate_card" in names and "mart.v_pbi_fact_accident" in names
    for path in sqlrun.sql_files(sqlrun.OUTPUT_FOLDER):
        text = path.read_text(encoding="utf-8")
        for name in re.findall(r"CREATE VIEW ([\w.]+)", text):
            assert f"DROP VIEW IF EXISTS {name} CASCADE" in text


# --------------------------------------------------------------------------- database


@pytest.fixture(scope="module")
def engine():
    try:
        from heli.db import get_engine

        eng = get_engine()
        with eng.connect():
            pass
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"database not available: {exc}")
    return eng


def test_rate_card_matches_phase3_and_4b_tables(engine):
    card = export.read_rate_card(engine).set_index("mission_key")
    own = pd.read_sql(
        "SELECT mission_key, rate_per_100k, mc_lower, mc_upper FROM mart.rate_estimates "
        "WHERE scope = 'mission' AND variant = 'primary' AND measure = 'accidents' "
        "AND period = '2008-2024 (excl. 2011)'",
        engine,
    ).set_index("mission_key")
    hull = pd.read_sql(
        "SELECT mission_key, rate_per_100k FROM mart.hull_liability_rates "
        "WHERE measure = 'hull_loss' AND mission_key <> 'ALL'",
        engine,
    ).set_index("mission_key")
    assert len(card) == 10
    pd.testing.assert_series_equal(
        card["accident_rate"].sort_index(), own["rate_per_100k"].sort_index(), check_names=False
    )
    pd.testing.assert_series_equal(
        card["accident_lower"].sort_index(), own["mc_lower"].sort_index(), check_names=False
    )
    pd.testing.assert_series_equal(
        card["hull_loss_rate"].sort_index(), hull["rate_per_100k"].sort_index(), check_names=False
    )
    # mission hours add up to the all-mission hours of the same period
    total = pd.read_sql(
        "SELECT hours FROM mart.rate_estimates WHERE scope = 'all_missions' "
        "AND variant = 'primary' AND measure = 'accidents' "
        "AND period = '2008-2024 (excl. 2011)'",
        engine,
    )["hours"].iloc[0]
    assert card["hours"].sum() == pytest.approx(total)


def test_committed_workbook_matches_the_database(engine):
    """excel/underwriting_calculator.xlsx holds the current rate card."""
    if not export.EXCEL_PATH.exists():
        pytest.skip("workbook not built yet")
    fresh = export.workbook_bytes(export.build_workbook(export.read_rate_card(engine)))
    assert export.rates_signature(export.EXCEL_PATH) == export.rates_signature(fresh)
