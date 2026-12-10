"""`python -m heli env-check`: confirm the machine is ready for the pipeline.

Checks, in order:
1. Python version and bitness (must be 64-bit to match the 64-bit Access ODBC driver).
2. The Microsoft Access ODBC driver is visible to pyodbc (used to read the NTSB .mdb).
3. PostgreSQL is reachable with the credentials in `.env`.
Each check prints OK / FAIL with a hint; the command exits non-zero if any check fails.
"""

from __future__ import annotations

import platform
import struct
import sys

ACCESS_DRIVER = "Microsoft Access Driver (*.mdb, *.accdb)"


def _check_python() -> bool:
    bits = struct.calcsize("P") * 8
    ok = sys.version_info >= (3, 11) and bits == 64
    print(f"[{'OK' if ok else 'FAIL'}] Python {platform.python_version()} ({bits}-bit)")
    if not ok:
        print("       Need Python 3.11+ 64-bit.")
    return ok


def _check_access_driver() -> bool:
    try:
        import pyodbc
    except ImportError:
        print("[FAIL] pyodbc not installed (pip install -r requirements.txt)")
        return False
    drivers = pyodbc.drivers()
    ok = ACCESS_DRIVER in drivers
    print(f"[{'OK' if ok else 'FAIL'}] ODBC driver '{ACCESS_DRIVER}' visible to pyodbc")
    if not ok:
        print(f"       Drivers seen: {drivers}")
    return ok


def _check_postgres() -> bool:
    # Connect to the built-in 'postgres' database, not the project database: on a clean
    # machine the project database does not exist yet (`load-raw` creates it), and that
    # is not an error.
    try:
        import os

        from heli.db import pg_connect

        target = os.environ.get("PGDATABASE", "")
        with pg_connect("postgres") as conn:
            version = conn.execute("SHOW server_version").fetchone()[0]
            exists = conn.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s", (target,)
            ).fetchone()
        major = int(str(version).split(".")[0])
        ok = major >= 16
        print(f"[{'OK' if ok else 'FAIL'}] PostgreSQL server {version}")
        if exists:
            print(f"[OK] database '{target}' exists")
        else:
            print(f"[INFO] database '{target}' does not exist yet; `load-raw` creates it")
        return ok
    except Exception as exc:  # report any connection problem in plain words
        print(f"[FAIL] PostgreSQL not reachable: {type(exc).__name__}: {exc}")
        return False


def run() -> int:
    results = [_check_python(), _check_access_driver(), _check_postgres()]
    return 0 if all(results) else 1
