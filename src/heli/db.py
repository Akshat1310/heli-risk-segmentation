"""Database connection helpers.

Connection details come from the PG* variables in `.env`. The password is never written
into code or logs.
"""

from __future__ import annotations

import os

import psycopg
from psycopg import sql
from sqlalchemy import URL, Engine, create_engine

from heli import config  # noqa: F401  (importing config loads .env)


def _settings(dbname: str | None = None) -> dict:
    missing = [k for k in ("PGUSER", "PGPASSWORD", "PGDATABASE") if not os.getenv(k)]
    if missing:
        raise RuntimeError(
            f"Missing {', '.join(missing)} in .env - copy .env.example to .env and fill it in."
        )
    return {
        "host": os.getenv("PGHOST", "localhost"),
        "port": int(os.getenv("PGPORT", "5432")),
        "user": os.environ["PGUSER"],
        "password": os.environ["PGPASSWORD"],
        "dbname": dbname or os.environ["PGDATABASE"],
    }


def get_engine() -> Engine:
    """SQLAlchemy engine (psycopg v3 driver) - used by pandas read_sql in notebooks."""
    s = _settings()
    url = URL.create(
        drivername="postgresql+psycopg",
        username=s["user"],
        password=s["password"],
        host=s["host"],
        port=s["port"],
        database=s["dbname"],
    )
    return create_engine(url, future=True)


def pg_connect(dbname: str | None = None, autocommit: bool = False) -> psycopg.Connection:
    """Plain psycopg connection (used for DDL and fast COPY loads)."""
    return psycopg.connect(**_settings(dbname), autocommit=autocommit)


def ensure_database() -> None:
    """Create the project database if it does not exist yet (safe to run repeatedly)."""
    target = _settings()["dbname"]
    with pg_connect("postgres", autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (target,)).fetchone()
        if not exists:
            conn.execute(
                sql.SQL("CREATE DATABASE {} ENCODING 'UTF8' TEMPLATE template0").format(
                    sql.Identifier(target)
                )
            )
            print(f"created database {target}")
