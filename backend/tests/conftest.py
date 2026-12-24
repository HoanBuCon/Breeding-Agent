"""Shared fixtures. Database fixtures need the PostgreSQL container: ``docker compose up -d db``."""

import os
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import NoReturn

import psycopg
import pytest
from pydantic import ValidationError
from sqlalchemy import Engine, insert, text
from sqlalchemy.orm import Session

from helpdesk.assembly import TABLES
from helpdesk.core import db_admin
from helpdesk.core.clock import FrozenClock
from helpdesk.core.config import Settings
from helpdesk.core.db import make_engine
from helpdesk.core.rng import SeededRng
from helpdesk.models import schema
from helpdesk.models.integration import IntegrationState

# A developer's .env may select a model-backed mode; tests must never load real models by accident
# (the ones that do are marked ``models`` and build their own settings).
os.environ["RETRIEVAL_MODE"] = "bm25"
# Nor may it point the tests at an external system.
os.environ["TICKET_DESK"] = "core"
os.environ["IDENTITY_PROVIDER"] = "simulated"
# Nor split the application into services or databases; the tests that do so say it themselves.
os.environ["AGENT_DB_NAME"] = ""
os.environ["AGENT_BASE_URL"] = ""

# The database is dropped at the start of a run, so parallel runs need different names.
TEST_DB = os.environ.get("HELPDESK_TEST_DB", db_admin.TEST_DATABASE)
FROZEN_START = datetime(2026, 1, 5, 8, 0, tzinfo=UTC)  # a Monday, start of the working day


def _unavailable(reason: str) -> NoReturn:
    # A silent skip in CI would turn the database tests into a green no-op.
    if os.environ.get("CI"):
        pytest.fail(reason, pytrace=False)
    pytest.skip(reason)


@pytest.fixture(scope="session")
def settings() -> Settings:
    try:
        return Settings(db_name=TEST_DB)  # pyright: ignore[reportCallIssue]
    except ValidationError as error:
        _unavailable(f"settings are incomplete (copy .env.example to .env): {error.error_count()}")


@pytest.fixture
def frozen_clock() -> FrozenClock:
    return FrozenClock(FROZEN_START)


@pytest.fixture
def seeded_rng() -> SeededRng:
    return SeededRng("tests")


@pytest.fixture(scope="session")
def test_database(settings: Settings) -> str:
    """Build ``helpdesk_test`` once per run with the same code as ``helpdesk-admin reset-db``."""
    try:
        db_admin.connect(settings, "admin", "postgres").close()
    except psycopg.OperationalError as error:
        _unavailable(f"PostgreSQL is not reachable: {type(error).__name__}")
    schema.reset_database(settings, TEST_DB, TABLES)
    return TEST_DB


@pytest.fixture(scope="session")
def app_engine(settings: Settings, test_database: str) -> Iterator[Engine]:
    engine = make_engine(settings, role="app", database=test_database)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def owner_engine(settings: Settings, test_database: str) -> Iterator[Engine]:
    engine = make_engine(settings, role="owner", database=test_database)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def _table_state() -> dict[str, bool]:
    return {"dirty": False}


def _truncate_if_dirty(engine: Engine, state: dict[str, bool]) -> None:
    # Cleaning at the start of the next test, not at teardown: an app-role transaction of the
    # finishing test may still hold locks that TRUNCATE would wait for.
    if state["dirty"]:
        names = ", ".join(
            f'"{table.name}"' for group in TABLES for table in group.metadata.sorted_tables
        )
        with engine.begin() as connection:
            connection.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
            # A database always has its one state row; a test may have changed it.
            connection.execute(insert(IntegrationState))
        state["dirty"] = False


@pytest.fixture
def session(
    app_engine: Engine, owner_engine: Engine, _table_state: dict[str, bool]
) -> Iterator[Session]:
    """Application-role session; everything it writes, commits included, is rolled back."""
    _truncate_if_dirty(owner_engine, _table_state)
    with app_engine.connect() as connection:
        outer = connection.begin()
        db_session = Session(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        try:
            yield db_session
        finally:
            db_session.close()
            outer.rollback()


@pytest.fixture
def owner_session(owner_engine: Engine, _table_state: dict[str, bool]) -> Iterator[Session]:
    """Owner-role session for preparing rows the app role may not write.

    It commits for real so that app sessions can see the rows; the tables are emptied before the
    next test.
    """
    _truncate_if_dirty(owner_engine, _table_state)
    with Session(owner_engine, expire_on_commit=False) as db_session:
        try:
            yield db_session
        finally:
            db_session.rollback()
            _table_state["dirty"] = True
