"""Two databases for the whole run, built the way ``reset-db`` builds a split deployment."""

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from pydantic import SecretStr
from service_support import Boundary, Databases, open_boundary
from sqlalchemy import Engine, insert, select, text
from sqlalchemy.orm import Session

from agent67.checkpoint import open_checkpointer, setup_checkpoint_tables
from agent67.models.schema import AGENT_TABLES
from helpdesk import assembly
from helpdesk.core.config import DatabaseSide, Settings
from helpdesk.core.db import make_engine
from helpdesk.models.integration import IntegrationState
from helpdesk.models.schema import CORE_TABLES


@pytest.fixture(scope="session")
def databases(settings: Settings, test_database: str) -> Iterator[Databases]:
    # Passwords of .env win, so that a test run does not change those of a deployment.
    passwords = {
        name: getattr(settings, name).get_secret_value() or f"test-only-{name}"
        for name in ("agent_db_owner_password", "agent_db_app_password")
    }
    split = settings.model_copy(
        update={
            "agent_db_name": f"{test_database}_agent",
            **{name: SecretStr(value) for name, value in passwords.items()},
        }
    )
    core_name = f"{test_database}_core"
    assembly.reset_databases(split, core_name, populate=lambda _core, _agent: None)
    setup_checkpoint_tables(split, split.agent_db_name)
    split = split.model_copy(update={"db_name": core_name})
    engines = [
        make_engine(split, role="app"),
        make_engine(split, role="owner"),
        make_engine(split, role="app", side=DatabaseSide.AGENT),
        make_engine(split, role="owner", side=DatabaseSide.AGENT),
    ]
    yield Databases(split, *engines)
    for engine in engines:
        engine.dispose()


def _truncate(engine: Engine, names: list[str]) -> None:
    listed = ", ".join(f'"{name}"' for name in names)
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {listed} RESTART IDENTITY CASCADE"))


@pytest.fixture
def two_databases(databases: Databases) -> Databases:
    """The two databases, emptied. The marks of their data stay as they were built."""
    with databases.core.connect() as connection:
        code = connection.scalar(select(IntegrationState.data_code))
    _truncate(databases.core_owner, [t.name for t in CORE_TABLES.metadata.sorted_tables])
    with databases.core_owner.begin() as connection:
        connection.execute(insert(IntegrationState).values(data_code=code))
    _truncate(
        databases.agent_owner,
        [t.name for t in AGENT_TABLES.metadata.sorted_tables if t.name != "data_mark"],
    )
    return databases


@pytest.fixture
def core_session(two_databases: Databases) -> Iterator[Session]:
    with Session(two_databases.core_owner, expire_on_commit=False) as session:
        yield session


@pytest.fixture(scope="session")
def agent_saver(databases: Databases) -> Iterator[Any]:
    with open_checkpointer(databases.settings) as checkpointer:
        yield checkpointer


@pytest.fixture
def open_form(
    two_databases: Databases, agent_saver: Any, frozen_clock: Any, seeded_rng: Any
) -> Callable[..., Boundary]:
    def open_one(form: str, script: Any, **options: Any) -> Boundary:
        return open_boundary(
            form, two_databases, agent_saver, frozen_clock, seeded_rng, script, **options
        )

    return open_one
