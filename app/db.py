"""Database connection. Settings come from environment variables (never hard-coded)."""

import os

import psycopg
from psycopg.rows import dict_row


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if url:
        return url
    # Build it from the same variables the Postgres container uses
    user = os.environ.get("POSTGRES_USER", "wiremit")
    password = os.environ.get("POSTGRES_PASSWORD", "")
    host = os.environ.get("POSTGRES_HOST", "localhost")
    port = os.environ.get("POSTGRES_PORT", "5432")
    name = os.environ.get("POSTGRES_DB", "wiremit")
    return f"postgresql://{user}:{password}@{host}:{port}/{name}"


def connect() -> psycopg.Connection:
    """One short-lived connection per request; rows come back as dicts."""
    return psycopg.connect(database_url(), row_factory=dict_row, connect_timeout=5)
