"""Run the SQL pipeline: `build-clean`, `build-mart`, `checks` and the Phase 5 output views.

Every transformation lives in numbered .sql files under sql/; this module only
  1. copies the hand-reviewed reference CSVs (and FAA public-use hours) into `raw`
     as exact copies, so SQL can join to them,
  2. executes the .sql files of one folder in file-name order, each in one transaction,
  3. runs the data-quality checks and stops the pipeline when one fails,
  4. (Phase 5) builds the output views in sql/06_outputs on top of the tables that
     `analysis` writes, and runs their checks in sql/07_output_checks (D-020).
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

import psycopg
from psycopg import sql

from heli import faa
from heli.config import REFERENCE_DIR, SQL_DIR
from heli.db import pg_connect

# reference CSV -> raw table (all columns loaded as text: an exact copy of the file)
REFERENCE_TABLES = {
    "mission_crosswalk.csv": "ref_mission_crosswalk",
    "phase_groups.csv": "ref_phase_groups",
    "occurrence_groups.csv": "ref_occurrence_groups",
    "faa_hours_2011_forecast.csv": "ref_faa_hours_2011_forecast",  # D-003
}


def load_reference(conn: psycopg.Connection) -> None:
    """Copy each reference CSV into raw.ref_* unchanged (text columns, same header)."""
    conn.execute("CREATE SCHEMA IF NOT EXISTS raw")
    for file_name, table in REFERENCE_TABLES.items():
        with open(REFERENCE_DIR / file_name, newline="", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        header, body = rows[0], rows[1:]
        ident = sql.Identifier("raw", table)
        conn.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(ident))
        conn.execute(
            sql.SQL("CREATE TABLE {} ({})").format(
                ident,
                sql.SQL(", ").join(sql.SQL("{} text").format(sql.Identifier(c)) for c in header),
            )
        )
        with conn.cursor().copy(sql.SQL("COPY {} FROM STDIN").format(ident)) as cp:
            for r in body:
                cp.write_row(r)
        print(f"  raw.{table:28s} {len(body):>5} rows  <- reference/{file_name}")


def load_public_use(conn: psycopg.Connection) -> None:
    """FAA Table 3.3 public-use rotorcraft hours -> raw.faa_public_use_hours (decision D-002)."""
    df = faa.parse_public_use_all()
    conn.execute("DROP TABLE IF EXISTS raw.faa_public_use_hours")
    conn.execute(
        "CREATE TABLE raw.faa_public_use_hours (year integer, engine_type text, "
        "hours double precision, std_error_pct double precision, derived boolean, "
        "source_table text)"
    )
    with conn.cursor().copy("COPY raw.faa_public_use_hours FROM STDIN") as cp:
        for r in df.itertuples(index=False, name=None):
            cp.write_row([v.item() if hasattr(v, "item") else v for v in r])
    print(f"  raw.faa_public_use_hours       {len(df):>5} rows  <- FAA Table 3.3")


def sql_files(folder: str) -> list[Path]:
    return sorted((SQL_DIR / folder).glob("*.sql"))


def run_folder(conn: psycopg.Connection, folder: str) -> None:
    """Execute every .sql file of sql/<folder> in name order (one transaction per file)."""
    for path in sql_files(folder):
        conn.execute(path.read_text(encoding="utf-8"))
        conn.commit()
        print(f"  ran {folder}/{path.name}")


def build_clean() -> int:
    with pg_connect() as conn:
        load_reference(conn)
        load_public_use(conn)
        conn.commit()
        run_folder(conn, "02_clean")
    return 0


def build_mart() -> int:
    with pg_connect() as conn:
        run_folder(conn, "03_mart")
        run_folder(conn, "05_views")
    return 0


CHECK_COLUMNS = ["check_file", "check_name", "n_bad", "max_allowed", "detail"]


def _check_rows(conn: psycopg.Connection, folder: str) -> list[dict]:
    """Run every check file of sql/<folder>; each returns (check_name, n_bad, max_allowed,
    detail) rows."""
    results = []
    for path in sql_files(folder):
        cur = conn.execute(path.read_text(encoding="utf-8"))
        for name, n_bad, max_allowed, detail in cur.fetchall():
            results.append(
                {
                    "check_file": path.name,
                    "check_name": name,
                    "n_bad": float(n_bad),
                    "max_allowed": float(max_allowed),
                    "detail": detail,
                }
            )
    return results


def _print_checks(results: list[dict]) -> list[dict]:
    """Print PASS/FAIL lines and return the failed checks."""
    for r in results:
        ok = "PASS" if r["n_bad"] <= r["max_allowed"] else "FAIL"
        print(f"  {ok} {r['check_name']:45s} {r['n_bad']:>10g} (max {r['max_allowed']:g})")
    return [r for r in results if r["n_bad"] > r["max_allowed"]]


def run_checks(verbose: bool = True) -> list[dict]:
    """Run sql/04_checks. Each file is one SELECT returning (check_name, n_bad, max_allowed,
    detail); a check passes when n_bad <= max_allowed. Results are stored in
    mart.dq_check_results (for the data-quality report) and returned."""
    with pg_connect() as conn:
        results = _check_rows(conn, "04_checks")
        conn.execute("CREATE SCHEMA IF NOT EXISTS mart")
        conn.execute("DROP TABLE IF EXISTS mart.dq_check_results")
        conn.execute(
            "CREATE TABLE mart.dq_check_results (check_file text, check_name text, "
            "n_bad double precision, max_allowed double precision, detail text, "
            "passed boolean, run_at timestamptz DEFAULT now())"
        )
        for r in results:
            conn.execute(
                "INSERT INTO mart.dq_check_results (check_file, check_name, n_bad, "
                "max_allowed, detail, passed) VALUES (%s, %s, %s, %s, %s, %s)",
                (*[r[c] for c in CHECK_COLUMNS], r["n_bad"] <= r["max_allowed"]),
            )
    if verbose:
        _print_checks(results)
    return results


def checks() -> int:
    failed = [r for r in run_checks() if r["n_bad"] > r["max_allowed"]]
    if failed:
        print(f"FAILED: {len(failed)} data-quality check(s) - pipeline stopped.")
        for r in failed:
            print(f"   - {r['check_name']}: {r['detail']}")
        return 1
    print("All data-quality checks passed.")
    return 0


# ------------------------------------------------------------------ Phase 5 output views

OUTPUT_FOLDER = "06_outputs"
OUTPUT_CHECK_FOLDER = "07_output_checks"


def output_view_names() -> list[str]:
    """Every view created in sql/06_outputs (read from the files, so the list never drifts)."""
    names: list[str] = []
    for path in sql_files(OUTPUT_FOLDER):
        names += re.findall(r"CREATE VIEW ([\w.]+)", path.read_text(encoding="utf-8"))
    return names


def drop_output_views(conn) -> None:
    """Drop the output views before `analysis` replaces the tables they read.

    pandas `to_sql(if_exists="replace")` runs a plain DROP TABLE, which PostgreSQL refuses
    while a view depends on the table. `build_outputs` recreates the views afterwards.
    Works with a psycopg connection or a SQLAlchemy connection.
    """
    for name in output_view_names():
        stmt = f"DROP VIEW IF EXISTS {name} CASCADE"
        if isinstance(conn, psycopg.Connection):
            conn.execute(stmt)
        else:
            from sqlalchemy import text

            conn.execute(text(stmt))


def build_outputs() -> int:
    """Create the Phase 5 output views, then run their checks; 1 = a check failed."""
    with pg_connect() as conn:
        run_folder(conn, OUTPUT_FOLDER)
        failed = _print_checks(_check_rows(conn, OUTPUT_CHECK_FOLDER))
    if failed:
        print(f"FAILED: {len(failed)} output check(s) - pipeline stopped.")
        for r in failed:
            print(f"   - {r['check_name']}: {r['detail']}")
        return 1
    print("All output checks passed.")
    # `build-mart` drops these views (CASCADE), and `checks` runs before `analysis`, so the
    # data dictionary is regenerated here to include them.
    from heli import quality

    quality.write_reports()
    return 0
