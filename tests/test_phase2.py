"""Phase 2 tests: reference files, SQL file conventions, FAA public-use helper, and (when
the database is reachable) that the SQL crosswalk gives exactly the Python crosswalk."""

import math
import re

import pandas as pd
import pytest

from heli import crosswalk, faa
from heli.config import REFERENCE_DIR, SQL_DIR

# --------------------------------------------------------------------------- reference


@pytest.mark.parametrize(
    ("file", "key", "group"),
    [
        ("phase_groups.csv", "phase_code", "phase_group"),
        ("occurrence_groups.csv", "occurrence_code", "event_group"),
    ],
)
def test_reference_groups_are_valid(file, key, group):
    df = pd.read_csv(REFERENCE_DIR / file, dtype=str, keep_default_na=False)
    assert not df[key].duplicated().any(), "a code appears twice"
    assert df[key].str.fullmatch(r"\d{3}").all(), "codes are 3 digits (kept as text)"
    assert (df[group].str.strip() != "").all(), "every code needs a group"
    assert (df["rationale"].str.strip() != "").all(), "every code needs a rationale"
    assert df[group].nunique() <= 10, "groups must stay few enough to model"


# --------------------------------------------------------------------------- SQL files

SQL_FOLDERS = ["02_clean", "03_mart", "04_checks", "05_views", "06_outputs", "07_output_checks"]


@pytest.mark.parametrize("folder", SQL_FOLDERS)
def test_sql_files_are_numbered(folder):
    files = sorted((SQL_DIR / folder).glob("*.sql"))
    assert files, f"no SQL in {folder}"
    assert all(re.match(r"\d{2}_\w+\.sql$", f.name) for f in files)


@pytest.mark.parametrize("folder", ["02_clean", "03_mart", "05_views", "06_outputs"])
def test_every_create_is_idempotent(folder):
    """Each CREATE TABLE/VIEW must be preceded by a DROP ... IF EXISTS of the same object,
    so every file can be re-run safely."""
    for f in (SQL_DIR / folder).glob("*.sql"):
        text = f.read_text(encoding="utf-8")
        for kind, name in re.findall(r"CREATE (TABLE|VIEW) ([\w.]+)", text):
            assert re.search(rf"DROP {kind} IF EXISTS {re.escape(name)}\b", text), (
                f"{f.name}: CREATE {kind} {name} has no matching DROP {kind} IF EXISTS"
            )


def test_sql_never_drops_outside_our_schemas():
    for f in SQL_DIR.rglob("*.sql"):
        text = f.read_text(encoding="utf-8").upper()
        assert "DROP DATABASE" not in text and "DROP SCHEMA" not in text, f.name
        for target in re.findall(r"DROP (?:TABLE|VIEW) IF EXISTS ([\w.]+)", text):
            assert target.split(".")[0] in ("CLEAN", "MART"), f"{f.name}: drops {target}"


# --------------------------------------------------------------------------- FAA helper


def test_combine_adds_hours_and_variances():
    hours, se = faa._combine([(300.0, 10.0), (400.0, 5.0)])
    assert hours == 700.0
    assert math.isclose(se, 100 * math.sqrt(30**2 + 20**2) / 700)
    assert faa._combine([(1.0, None), (2.0, 1.0)]) == (3.0, None)


# --------------------------------------------------------------------------- database


@pytest.fixture(scope="module")
def engine():
    try:
        from heli.db import get_engine

        eng = get_engine()
        with eng.connect() as c:
            c.exec_driver_sql("SELECT 1 FROM clean.heli_accident LIMIT 1")
        return eng
    except Exception as exc:  # no .env, server down, or pipeline not built yet
        pytest.skip(f"database not available: {exc}")


def test_sql_crosswalk_matches_python_crosswalk(engine):
    """The crosswalk is applied in SQL (LATERAL join) and in Python; they must agree."""
    df = pd.read_sql(
        "SELECT ev_id, aircraft_key, far_part, type_fly, air_medical, site_seeing, "
        "mission_segment AS sql_segment FROM clean.heli_accident",
        engine,
    )
    py = crosswalk.apply(df)
    mismatch = py[py.sql_segment != py.mission_segment]
    assert mismatch.empty, mismatch.head()
