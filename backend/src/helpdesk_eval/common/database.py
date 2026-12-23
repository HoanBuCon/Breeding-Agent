"""One throwaway database per evaluation run, cloned from the sealed template (FR-EVAL-03)."""

import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from psycopg import sql
from sqlalchemy import Engine, text

from helpdesk.core import db_admin
from helpdesk.core.config import EVAL_DB_PREFIX, RetrievalModeName, Settings
from helpdesk.core.retrieval import RetrievalModels


@dataclass(slots=True)
class RunDatabase:
    """``drop_seconds`` is filled in when the ``with`` block of ``run_database`` ends."""

    name: str
    create_seconds: float
    drop_seconds: float = 0.0


def new_run_database_name() -> str:
    return f"{EVAL_DB_PREFIX}{uuid.uuid4().hex[:16]}"


UNEMBEDDED_CHUNKS = """
SELECT count(*) FROM document_chunks
WHERE embedding IS NULL OR embedding_model IS DISTINCT FROM :name
"""


def require_vectors(engine: Engine, mode: RetrievalModeName, models: RetrievalModels) -> None:
    """Refuse a database whose chunks lack the vectors ``mode`` needs. The search would fall
    back to bm25 on its own and the run would be reported as if it had used the other mode.
    ``engine`` is an owner engine, so row-level security hides nothing from the count."""
    if mode == "bm25" or models.embedder is None:
        return
    with engine.connect() as connection:
        missing = connection.execute(
            text(UNEMBEDDED_CHUNKS), {"name": models.embedder.name}
        ).scalar_one()
    if missing:
        raise ValueError(
            f"{missing} document chunk(s) have no vector from {models.embedder.name}: rebuild "
            f"the template with RETRIEVAL_MODE={mode} (helpdesk-admin create-template)"
        )


@contextmanager
def run_database(
    settings: Settings, template: str = db_admin.TEMPLATE_DATABASE
) -> Iterator[RunDatabase]:
    """Creates ``run_<random>`` from ``template`` and drops it on the way out, also after an
    error. Only the database created here is ever dropped."""
    name = new_run_database_name()
    db_admin.assert_managed_database(name)
    started = time.perf_counter()
    with db_admin.connect(settings, "admin", "postgres") as connection:
        connection.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE {} OWNER {}").format(
                sql.Identifier(name), sql.Identifier(template), sql.Identifier(db_admin.OWNER_ROLE)
            )
        )
    database = RunDatabase(name, time.perf_counter() - started)
    try:
        yield database
    finally:
        started = time.perf_counter()
        with db_admin.connect(settings, "admin", "postgres") as connection:
            connection.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
            )
        database.drop_seconds = time.perf_counter() - started
