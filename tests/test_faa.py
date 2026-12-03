"""Tests for the FAA Table 3.2 parser helpers (toy inputs; no raw files needed)."""

import math

import pandas as pd
import pytest

from heli import faa
from heli.config import RAW_DATA_DIR


@pytest.mark.parametrize(
    ("header", "in135", "expected"),
    [
        ("Per- sonal", False, "ga_personal"),
        ("General Aviation Use Business w/o crew", False, "ga_business"),
        ("General Aviation Use Business w/crew", False, "ga_corporate"),
        ("Busi- ness with paid crew", False, "ga_corporate"),
        ("Busi- ness without paid crew", False, "ga_business"),
        ("Cor- porate", False, "ga_corporate"),
        ("Aerial Apps", False, "ga_aerial_app_ag"),
        ("Aerial Other", False, "ga_aerial_app_other"),
        ("Air Med", False, "ga_air_med"),
        ("Air Med", True, "p135_air_med"),
        ("On-Demand FAR Part 135 Use Air Taxi", True, "p135_air_taxi"),
        ("", False, None),
    ],
)
def test_header_mapping(header, in135, expected):
    assert faa._category(header, in135) == expected


def test_suppressed_cell_is_flagged():
    assert faa._num("*") == (None, True)
    assert faa._num(" 1,234 ") == (1234.0, False)
    assert faa._num(float("nan")) == (None, False)


def test_derived_total_adds_hours_and_combines_standard_errors():
    rows = []
    for engine, hours, se in [("piston", 300.0, 10.0), ("turbine", 400.0, 5.0)]:
        for cat in faa.USE_CATEGORIES:
            rows.append(
                {
                    "engine_type": engine,
                    "use_category": cat,
                    "hours": hours,
                    "std_error_pct": se,
                    "suppressed": False,
                }
            )
    tot = faa._derive_total(pd.DataFrame(rows), 2005).set_index("use_category").loc["total"]
    assert tot.hours == 700.0
    # absolute SEs 30 and 20 -> sqrt(900 + 400) = 36.06 -> 5.15% of 700
    assert math.isclose(tot.std_error_pct, 100 * math.sqrt(30**2 + 20**2) / 700)
    assert tot.derived


def test_sum_check_catches_a_column_mix_up():
    rows = [
        {"engine_type": "total", "use_category": c, "hours": 10.0, "suppressed": False}
        for c in faa.USE_CATEGORIES[1:]
    ]
    rows.append(
        {"engine_type": "total", "use_category": "total", "hours": 999.0, "suppressed": False}
    )
    with pytest.raises(ValueError, match="check the column mapping"):
        faa._check_sums(pd.DataFrame(rows), "toy")


@pytest.mark.skipif(not (RAW_DATA_DIR / "faa").exists(), reason="raw FAA files not downloaded")
def test_real_files_parse_and_cover_every_survey_year():
    df = faa.parse_all()
    years = set(df.year)
    assert years == set(range(2005, 2025)) - {2011}  # FAA ran no survey for 2011
    assert set(df.engine_type) == {"total", "piston", "turbine"}
    assert not df.duplicated(["year", "engine_type", "use_category"]).any()
