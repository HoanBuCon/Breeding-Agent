"""LangGraph checkpointer on PostgreSQL (ADR-016): tables in schema ``lg``, created by the owner."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Literal

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from helpdesk.core.config import AgentSettings, DatabaseSide
from helpdesk.core.db_admin import CHECKPOINT_SCHEMA

# Verified by scripts/spikes/langgraph_pg_spike.py. The search_path must be exactly the schema:
# 'lg,public' silently falls back to creating the tables in public when lg is missing.
_SEARCH_PATH = f"-c search_path={CHECKPOINT_SCHEMA}"
_CHECKPOINT_KWARGS: dict[str, Any] = {
    "autocommit": True,  # setup() runs CREATE INDEX CONCURRENTLY
    "row_factory": dict_row,  # PostgresSaver reads rows as dicts
    "prepare_threshold": 0,
    "options": _SEARCH_PATH,
}


def _connection_kwargs(
    settings: AgentSettings, role: Literal["owner", "app"], database: str
) -> dict[str, Any]:
    # Passed as keywords rather than a conninfo string so the password is never rendered.
    url = settings.db_url(role, database, side=DatabaseSide.AGENT)
    return {
        "host": url.host,
        "port": url.port,
        "user": url.username,
        "password": url.password,
        "dbname": url.database,
        **_CHECKPOINT_KWARGS,
    }


def setup_checkpoint_tables(settings: AgentSettings, database: str) -> None:
    """Create the checkpoint tables in ``lg``. Owner role only: the app role has no CREATE."""
    with psycopg.connect(**_connection_kwargs(settings, "owner", database)) as conn:  # pyright: ignore[reportCallIssue, reportArgumentType]
        PostgresSaver(conn).setup()  # pyright: ignore[reportArgumentType]


@contextmanager
def open_checkpointer(
    settings: AgentSettings, database: str | None = None, *, max_size: int = 4
) -> Iterator[PostgresSaver]:
    """``PostgresSaver`` over a connection pool of the app role; closes the pool on exit."""
    database = database or settings.database_name(DatabaseSide.AGENT)
    kwargs = _connection_kwargs(settings, "app", database)
    pool = ConnectionPool(
        conninfo="",
        kwargs=kwargs,
        min_size=1,
        max_size=max_size,
        open=False,
        # Like pool_pre_ping of the engines: a connection the server has closed is replaced.
        check=ConnectionPool.check_connection,
    )
    pool.open(wait=True, timeout=20)
    try:
        yield PostgresSaver(pool)  # pyright: ignore[reportArgumentType]
    finally:
        pool.close()
