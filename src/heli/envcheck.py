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
    try:
        from sqlalchemy import text

        from heli.db import get_engine

        with get_engine().connect() as conn:
            version = conn.execute(text("SHOW server_version")).scalar_one()
        major = int(str(version).split(".")[0])
        ok = major >= 16
        print(f"[{'OK' if ok else 'FAIL'}] PostgreSQL server {version}")
        return ok
    except Exception as exc:  # report any connection problem in plain words
        print(f"[FAIL] PostgreSQL not reachable: {type(exc).__name__}: {exc}")
        return False


def run() -> int:
    results = [_check_python(), _check_access_driver(), _check_postgres()]
    return 0 if all(results) else 1
