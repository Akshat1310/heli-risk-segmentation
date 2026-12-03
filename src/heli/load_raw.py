"""`python -m heli load-raw`: copy source data into PostgreSQL schema `raw`, unchanged.

What "unchanged" means here:
  * every row and every value is copied as it is in the source (no trimming, no decoding,
    no filtering); cleaning happens later in SQL (schema `clean`).
  * the only changes are to NAMES, so they are easy to use in SQL: table names get a source
    prefix (avall_ / pre2008_) and column names are lower-cased with spaces -> underscores.
  * Access column types are mapped to the closest PostgreSQL type (see ACCESS_TO_PG).

Every load is recorded in raw.load_log with the source row count and the loaded row count;
if they differ the step fails.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

import psycopg
from psycopg import sql

from heli import download, faa, mdb
from heli.db import ensure_database, pg_connect

# Which MDB tables to copy. avall: everything that has rows (it is our main source).
# Pre2008: only what the Q4 replication needs (counts, injury severity, category, purpose).
PRE2008_TABLES = ["events", "aircraft", "engines", "injury", "NTSB_Admin"]

ACCESS_TO_PG = {
    "VARCHAR": "text",
    "LONGCHAR": "text",
    "CHAR": "text",
    "DATETIME": "timestamp",
    "SMALLINT": "integer",
    "INTEGER": "integer",
    "BYTE": "integer",
    "COUNTER": "integer",
    "REAL": "double precision",
    "DOUBLE": "double precision",
    "DECIMAL": "numeric",
    "CURRENCY": "numeric",
    "BIT": "boolean",
}


def pg_name(name: str) -> str:
    """'Category of Data' -> 'category_of_data', 'Aircraft_Key' -> 'aircraft_key'."""
    return re.sub(r"[^0-9a-z]+", "_", name.strip().lower()).strip("_")


def _copy_rows(
    conn: psycopg.Connection, table: str, columns: list[str], types: list[str], rows
) -> None:
    """Create raw.<table> and bulk-load `rows` (iterable of tuples) with COPY.

    Rows are streamed straight from the source driver: no pandas in between, so values
    keep their exact types (pandas would turn an integer column with blanks into floats).
    """
    cols = [pg_name(c) for c in columns]
    with conn.cursor() as cur:
        cur.execute(sql.SQL("DROP TABLE IF EXISTS raw.{}").format(sql.Identifier(table)))
        cur.execute(
            sql.SQL("CREATE TABLE raw.{} ({})").format(
                sql.Identifier(table),
                sql.SQL(", ").join(
                    sql.SQL("{} {}").format(sql.Identifier(c), sql.SQL(t))
                    for c, t in zip(cols, types, strict=True)
                ),
            )
        )
        copy_sql = sql.SQL("COPY raw.{} ({}) FROM STDIN").format(
            sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, cols))
        )
        with cur.copy(copy_sql) as cp:
            for row in rows:
                cp.write_row([None if _is_missing(v) else v for v in row])


def _index_and_analyze(conn: psycopg.Connection, table: str, cols: list[str]) -> None:
    """Index the join keys and collect planner statistics.

    Indexes and statistics do not change any data; without them PostgreSQL guesses table
    sizes badly after a bulk load and can pick a join plan that takes minutes, not ms.
    """
    keys = [c for c in ("ev_id", "aircraft_key") if c in cols]
    if keys:
        conn.execute(
            sql.SQL("CREATE INDEX ON raw.{} ({})").format(
                sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, keys))
            )
        )
    conn.execute(sql.SQL("ANALYZE raw.{}").format(sql.Identifier(table)))


def _is_missing(v) -> bool:
    return v is None or (isinstance(v, float) and v != v)  # NaN != NaN


def _log(conn, table, source, sha, n_source, n_loaded) -> None:
    conn.execute(
        "INSERT INTO raw.load_log (table_name, source_file, source_sha256, rows_source, "
        "rows_loaded, loaded_at) VALUES (%s, %s, %s, %s, %s, %s)",
        (table, source, sha, n_source, n_loaded, datetime.now(UTC)),
    )


def run() -> int:
    ensure_database()
    mdb_paths = mdb.extract_mdbs()
    plan = [
        ("avall", mdb_paths["avall.mdb"], "avall.zip", None),
        ("pre2008", mdb_paths["Pre2008.mdb"], "Pre2008.zip", PRE2008_TABLES),
    ]
    failures = []
    with pg_connect() as conn:
        conn.execute("CREATE SCHEMA IF NOT EXISTS raw")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS raw.load_log (table_name text, source_file text, "
            "source_sha256 text, rows_source bigint, rows_loaded bigint, loaded_at timestamptz)"
        )
        for prefix, path, zip_name, only in plan:
            sha = download.sha256(mdb.NTSB_DIR / zip_name)
            with mdb.connect(path) as src:
                tables = only or mdb.list_tables(src)
                for t in tables:
                    n_src = mdb.row_count(src, t)
                    if n_src == 0:
                        print(f"  skip {prefix}.{t} (empty)")
                        continue
                    meta = mdb.columns(src, t)
                    types = [ACCESS_TO_PG.get(ty.upper(), "text") for _, ty, _ in meta]
                    name = f"{prefix}_{pg_name(t)}"
                    _copy_rows(conn, name, [c for c, _, _ in meta], types, mdb.iter_rows(src, t))
                    n_loaded = conn.execute(
                        sql.SQL("SELECT count(*) FROM raw.{}").format(sql.Identifier(name))
                    ).fetchone()[0]
                    _index_and_analyze(conn, name, [pg_name(c) for c, _, _ in meta])
                    _log(conn, name, f"{zip_name}/{path.name}:{t}", sha, n_src, n_loaded)
                    flag = "OK " if n_src == n_loaded else "BAD"
                    print(f"  {flag} raw.{name:32s} {n_loaded:>9,} rows")
                    if n_src != n_loaded:
                        failures.append(name)
            conn.commit()

        # FAA hours (tidy, already validated by the parser's sum checks)
        hours = faa.parse_all()
        types = [
            "integer",
            "text",
            "text",
            "double precision",
            "double precision",
            "boolean",
            "boolean",
            "text",
        ]
        faa_rows = (
            tuple(v.item() if hasattr(v, "item") else v for v in r)  # numpy -> Python types
            for r in hours.itertuples(index=False, name=None)
        )
        _copy_rows(conn, "faa_hours_by_use", list(hours.columns), types, faa_rows)
        n = conn.execute("SELECT count(*) FROM raw.faa_hours_by_use").fetchone()[0]
        _log(conn, "faa_hours_by_use", "data/raw/faa/cy*_ch3.*", None, len(hours), n)
        print(f"  {'OK ' if n == len(hours) else 'BAD'} raw.faa_hours_by_use {n:>9,} rows")
        conn.commit()

    if failures:
        print(f"FAILED: row counts differ for {failures}")
        return 1
    return 0
