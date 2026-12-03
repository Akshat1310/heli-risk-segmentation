"""Read the NTSB Microsoft Access (.mdb) files through the Access ODBC driver.

The MDB files are extracted from the downloaded zips into data/raw/ntsb/mdb/ and opened
READ-ONLY, so the raw snapshot is never modified.
"""

from __future__ import annotations

import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pandas as pd
import pyodbc

from heli.config import RAW_DATA_DIR

NTSB_DIR = RAW_DATA_DIR / "ntsb"
MDB_DIR = NTSB_DIR / "mdb"
DRIVER = "Microsoft Access Driver (*.mdb, *.accdb)"

# zip name -> mdb name inside it
ZIPS = {"avall.zip": "avall.mdb", "Pre2008.zip": "Pre2008.mdb"}


def extract_mdbs() -> dict[str, Path]:
    """Unzip each MDB once (skipped if already extracted). Returns {name: path}."""
    MDB_DIR.mkdir(parents=True, exist_ok=True)
    out: dict[str, Path] = {}
    for zip_name, mdb_name in ZIPS.items():
        target = MDB_DIR / mdb_name
        if not target.exists():
            with zipfile.ZipFile(NTSB_DIR / zip_name) as zf:
                # extract only the expected member, by exact name (no path tricks)
                with zf.open(mdb_name) as src, target.open("wb") as dst:
                    while chunk := src.read(1 << 20):
                        dst.write(chunk)
        out[mdb_name] = target
    return out


@contextmanager
def connect(mdb_path: Path) -> Iterator[pyodbc.Connection]:
    conn = pyodbc.connect(f"DRIVER={{{DRIVER}}};DBQ={mdb_path};ReadOnly=1;", autocommit=True)
    try:
        yield conn
    finally:
        conn.close()


def list_tables(conn: pyodbc.Connection) -> list[str]:
    """User tables only (Access system tables start with 'MSys')."""
    return sorted(
        t.table_name
        for t in conn.cursor().tables(tableType="TABLE")
        if not t.table_name.startswith("MSys")
    )


def row_count(conn: pyodbc.Connection, table: str) -> int:
    return conn.cursor().execute(f"SELECT COUNT(*) FROM [{table}]").fetchone()[0]


def columns(conn: pyodbc.Connection, table: str) -> list[tuple[str, str, int]]:
    """(column name, Access type name, size) in table order."""
    return [(c.column_name, c.type_name, c.column_size) for c in conn.cursor().columns(table=table)]


def iter_rows(conn: pyodbc.Connection, table: str, batch: int = 5000) -> Iterator[tuple]:
    """Stream a table's rows as tuples, exactly as the driver returns them."""
    cur = conn.cursor().execute(f"SELECT * FROM [{table}]")
    while rows := cur.fetchmany(batch):
        yield from (tuple(r) for r in rows)


def read_table(conn: pyodbc.Connection, table: str) -> pd.DataFrame:
    """Whole table as text-preserving DataFrame (typing happens later, in SQL)."""
    cur = conn.cursor().execute(f"SELECT * FROM [{table}]")
    cols = [d[0] for d in cur.description]
    return pd.DataFrame.from_records(cur.fetchall(), columns=cols)
