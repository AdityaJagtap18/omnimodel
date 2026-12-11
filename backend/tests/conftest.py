import os
import uuid

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://docutune:docutune@localhost:5439/docutune")
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("STORAGE_ROOT", os.path.join(os.path.dirname(__file__), "_storage"))
os.environ["ENABLE_OUTBOX_DISPATCHER"] = "false"
os.environ["ENABLE_RATE_LIMITING"] = "false"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.db.base import Base

settings = get_settings()

# Tests must never run against the same database as the dev/Docker Postgres instance: this
# fixture drops every table at session teardown, which would wipe a live app's schema out from
# under it if pointed at the same DB (this happened once during Phase 2.1 development). Derive
# a sibling "<db>_test" database from DATABASE_URL and create it on first run if missing.
_app_url = make_url(settings.database_url)
_test_db_name = f"{_app_url.database}_test"
_test_url = _app_url.set(database=_test_db_name)


def _ensure_test_database_exists() -> None:
    admin_engine = create_engine(_app_url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": _test_db_name}
        ).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{_test_db_name}"'))
    admin_engine.dispose()


_ensure_test_database_exists()
engine = create_engine(_test_url)
TestSessionLocal = sessionmaker(bind=engine)

# Some code — app.main's startup dispatch loop, and test/worker code paths — imports
# `SessionLocal`/`engine` directly from `app.db.session` at MODULE IMPORT TIME (`from
# app.db.session import SessionLocal`), which binds a local reference that this patch cannot
# reach after the fact. So this patch, and every import of `app.main`/`app.workers.*` that
# transitively imports `app.db.session`, must happen only after it, never before.
import app.db.session as app_db_session

app_db_session.engine = engine
app_db_session.SessionLocal = TestSessionLocal

from app.main import app  # noqa: E402 — must follow the app.db.session patch above
from app.models import *  # noqa: F401,F403,E402


@pytest.fixture(scope="session", autouse=True)
def _create_schema():
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(autouse=True)
def _clean_tables():
    yield
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(text(f'TRUNCATE TABLE "{table.name}" CASCADE'))


@pytest.fixture
def db_session():
    session = TestSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client():
    from app.db.session import get_db as real_get_db
    from app.deps import get_db as deps_get_db

    def _override_get_db():
        session = TestSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[deps_get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def unique_email() -> str:
    return f"user-{uuid.uuid4().hex[:10]}@example.com"
