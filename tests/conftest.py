"""Test setup: every API test starts from a fresh copy of schema.sql + seed.sql.

The tests need a real PostgreSQL. Set DATABASE_URL (or the POSTGRES_* variables) to a
database you don't mind wiping, e.g. the one started by docker compose.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db
from app.main import app

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def client():
    with db.connect() as conn:
        conn.execute((ROOT / "schema.sql").read_text(encoding="utf-8"))
        conn.execute((ROOT / "seed.sql").read_text(encoding="utf-8"))
    with TestClient(app) as test_client:
        yield test_client
