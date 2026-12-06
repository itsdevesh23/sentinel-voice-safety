"""Pytest fixtures providing isolated SQLite databases and FastAPI test clients."""

from pathlib import Path
from typing import Generator
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session, sessionmaker

from backend.app.database.session import Base, build_engine, get_db
from backend.app.main import create_app
from backend.app.services.sample_loader import seed_default_policies_and_config


@pytest.fixture()
def db_session_factory(tmp_path: Path):
    """Create a fresh SQLite database with WAL + FK pragmas per test."""
    db_file = tmp_path / "test_sentinel.db"
    engine = build_engine(f"sqlite:///{db_file}")

    @event.listens_for(engine, "connect")
    def _pragmas(conn, _):
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    with TestingSessionLocal() as seed_db:
        seed_default_policies_and_config(seed_db)

    try:
        yield TestingSessionLocal
    finally:
        engine.dispose()


@pytest.fixture()
def db(db_session_factory) -> Generator[Session, None, None]:
    session = db_session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_session_factory) -> Generator[TestClient, None, None]:
    """FastAPI TestClient backed by the isolated test SQLite database."""
    app = create_app()

    def override_get_db():
        session = db_session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    # Disable lifespan auto-seeding into default DB during isolated tests
    app.router.lifespan_context = lambda _: _noop_lifespan()
    with TestClient(app) as test_client:
        yield test_client


from contextlib import asynccontextmanager


@asynccontextmanager
async def _noop_lifespan():
    yield
