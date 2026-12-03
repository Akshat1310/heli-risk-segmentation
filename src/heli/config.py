"""Project-wide settings read from the environment (.env file).

Nothing secret is hard-coded here: values come from `.env`, which is gitignored.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# Repo root = two folders above this file (src/heli/config.py -> repo/)
REPO_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(REPO_ROOT / ".env")

RAW_DATA_DIR = REPO_ROOT / os.getenv("RAW_DATA_DIR", "data/raw")
INTERIM_DIR = REPO_ROOT / "data" / "interim"
SQL_DIR = REPO_ROOT / "sql"
REFERENCE_DIR = REPO_ROOT / "reference"

# One fixed seed for every random step, so results are reproducible.
SEED = int(os.getenv("HELI_SEED", "20240101"))

# Study window (reasons in docs/decisions.md and docs/validation.md)
FIRST_YEAR = 2008  # avall.mdb coverage starts here
LAST_RATE_YEAR = 2024  # last year with published FAA flight hours
REPLICATION_FIRST_YEAR = 2005  # Pre2008 data, Q4 replication only
