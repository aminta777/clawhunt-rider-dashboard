"""Pytest fixtures for the ClawHunt MVP contract tests.

Builds a FRESH temp SQLite DB per test session, seeds a small deterministic
dataset by importing the generator's seeding function, and serves the REAL
backend app (backend/app/main.py) with its DB dependency overridden to the
test DB.

Assumptions about the backend (per the shared contract / backend as built):
- App object: ``backend.app.main:app`` (sys.path includes repo root and
  backend/).
- DB session dependency: ``backend.app.database.get_db`` — overridden via
  ``app.dependency_overrides`` so every request uses the test DB.
- The DB engine is created at import from the DATABASE_URL env var, so the
  env var MUST be set before the app is imported (done in the
  session-scoped fixture below, before any backend import).
- Staff auth: ``Authorization: Bearer demo-staff-token`` (STAFF_TOKEN env,
  default "demo-staff-token").
"""

import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
for _p in (str(REPO_ROOT), str(REPO_ROOT / "backend"), str(REPO_ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

STAFF_TOKEN = "demo-staff-token"
AUTH_HEADERS = {"Authorization": f"Bearer {STAFF_TOKEN}"}

METRICS_ENDPOINTS = [
    "/api/v1/metrics/overview",
    "/api/v1/metrics/funnel",
    "/api/v1/metrics/channels",
    "/api/v1/metrics/concurrency",
    "/api/v1/metrics/qa",
]

SEED_EVENT_COUNT = 600  # target events; yields ~200 candidates (see report)


@pytest.fixture(scope="session")
def test_db(tmp_path_factory):
    """Create the temp DB, import the backend app, seed it. Yields a dict
    with the engine and the seeded summary counts."""
    db_path = tmp_path_factory.mktemp("clawhunt-test-db") / "test.db"
    db_url = f"sqlite:///{db_path}"
    os.environ["DATABASE_URL"] = db_url
    os.environ["STAFF_TOKEN"] = STAFF_TOKEN

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    # Import the app AFTER the env vars are set (engine binds at import).
    try:
        from backend.app.main import app
    except ImportError:
        from backend.app.app import app  # fallback module name
    from backend.app.database import get_db
    from backend.app.models import Base

    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)

    from generate_data import seed

    with Session(engine) as session:
        summary = seed(session, count=SEED_EVENT_COUNT, seed=42)
        session.commit()

    # Override the app's DB dependency so all requests hit the test DB.
    from sqlalchemy.orm import sessionmaker

    TestingSession = sessionmaker(bind=engine, autoflush=False,
                                  autocommit=False)

    def _test_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _test_get_db

    yield {"engine": engine, "app": app, "summary": summary, "db_url": db_url}


@pytest.fixture(scope="session")
def client(test_db):
    """TestClient with the staff auth header (session-scoped; tests are
    read-only GETs, so sharing one client is safe)."""
    from fastapi.testclient import TestClient

    with TestClient(test_db["app"], headers=AUTH_HEADERS) as c:
        yield c


@pytest.fixture(scope="session")
def anon_client(test_db):
    """TestClient WITHOUT any auth header, for the auth tests."""
    from fastapi.testclient import TestClient

    with TestClient(test_db["app"]) as c:
        yield c


@pytest.fixture(scope="session")
def db_engine(test_db):
    """Raw SQLAlchemy engine on the test DB, for metrics == SQL checks."""
    return test_db["engine"]


@pytest.fixture(scope="session")
def seed_summary(test_db):
    return test_db["summary"]
