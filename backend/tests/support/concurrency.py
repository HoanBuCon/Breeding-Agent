"""Several transactions at once, each on its own connection."""

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from helpdesk.core.errors import DomainError

_WAITING_FOR_A_LOCK = text(
    "SELECT count(*) FROM pg_stat_activity "
    "WHERE datname = current_database() AND wait_event_type = 'Lock'"
)


def run_in_parallel(
    app_engine: Engine,
    job: Callable[[Session, int], Any],
    *,
    workers: int,
    return_errors: bool = False,
) -> list[Any]:
    """The results of ``job(session, index)`` in index order, each committed. With
    ``return_errors`` a ``DomainError`` is rolled back and returned instead of raised."""

    def one(index: int) -> Any:
        with Session(app_engine) as db:
            try:
                value = job(db, index)
                db.commit()
            except DomainError as error:
                if not return_errors:
                    raise
                db.rollback()
                return error
            return value

    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(one, range(workers)))


def wait_until_blocked(session: Session) -> None:
    """Returns once some transaction of this database waits for a lock."""
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if session.execute(_WAITING_FOR_A_LOCK).scalar_one():
            return
        session.rollback()
        time.sleep(0.02)
    raise AssertionError("the second transaction never waited for a lock")
