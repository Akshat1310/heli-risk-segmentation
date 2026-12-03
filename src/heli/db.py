"""Database connection helper.

Builds a SQLAlchemy engine for the local PostgreSQL database from the PG* variables
in `.env`. The password is never written into code or logs.
"""

from __future__ import annotations

import os

from sqlalchemy import URL, Engine, create_engine

from heli import config  # noqa: F401  (importing config loads .env)


def get_engine() -> Engine:
    """Return a SQLAlchemy engine using the psycopg (v3) driver."""
    missing = [k for k in ("PGUSER", "PGPASSWORD", "PGDATABASE") if not os.getenv(k)]
    if missing:
        raise RuntimeError(
            f"Missing {', '.join(missing)} in .env - copy .env.example to .env and fill it in."
        )
    url = URL.create(
        drivername="postgresql+psycopg",
        username=os.environ["PGUSER"],
        password=os.environ["PGPASSWORD"],
        host=os.getenv("PGHOST", "localhost"),
        port=int(os.getenv("PGPORT", "5432")),
        database=os.environ["PGDATABASE"],
    )
    return create_engine(url, future=True)
