# ruff: noqa: S608  # table names come from our own metadata
"""Shared helpers of the seed tests."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine, insert, text

from helpdesk.models.base import Base
from helpdesk.models.integration import IntegrationState

NOW = datetime(2026, 1, 5, 8, 0, tzinfo=UTC)
LAST_PERSONA = "NV0031"
GENERATED_COUNT = 24


def truncate(engine: Engine) -> None:
    names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
        conn.execute(insert(IntegrationState))


def dump(engine: Engine) -> dict[str, list[tuple[Any, ...]]]:
    with engine.connect() as conn:
        return {
            t.name: [tuple(r) for r in conn.execute(text(f'SELECT * FROM "{t.name}" ORDER BY id'))]
            for t in Base.metadata.sorted_tables
            # Not sample data: its timestamp is that of the database, not of the seed clock.
            if t.name != IntegrationState.__tablename__
        }


def persona_codes(engine: Engine, query: str, **params: Any) -> set[str]:
    """Employee codes returned by ``query`` (first column), personas only."""
    with engine.connect() as conn:
        rows = conn.execute(text(query), {"last": LAST_PERSONA, **params}).scalars()
        return {code for code in rows if code <= LAST_PERSONA}


def scalar(engine: Engine, query: str, **params: Any) -> Any:
    with engine.connect() as conn:
        return conn.execute(text(query), params).scalar()
