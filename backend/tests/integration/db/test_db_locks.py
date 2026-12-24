"""Advisory locks of ADR-017 item 4."""

from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from helpdesk.core.config import Settings
from helpdesk.core.db import (
    LOCK_NS_CONVERSATION,
    LockTimeoutError,
    conversation_lock,
    lock_employee_quota,
    make_engine,
)

pytestmark = pytest.mark.db


@pytest.fixture
def engine(settings: Settings, test_database: str) -> Iterator[Engine]:
    # a dedicated, small pool: a lock leaking back into it would be noticed by the tests
    eng = make_engine(settings, role="app", database=test_database, pool_size=2, max_overflow=0)
    yield eng
    eng.dispose()


def advisory_locks(engine: Engine) -> int:
    with engine.connect() as conn:
        return int(
            conn.execute(
                text(
                    "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND classid = :ns"
                    " AND database ="
                    " (SELECT oid FROM pg_database WHERE datname = current_database())"
                ),
                {"ns": LOCK_NS_CONVERSATION},
            ).scalar_one()
        )


def test_second_holder_of_the_same_conversation_is_excluded(engine: Engine) -> None:
    with conversation_lock(engine, 41):
        with pytest.raises(LockTimeoutError) as caught, conversation_lock(engine, 41, timeout=0.2):
            pytest.fail("the lock must not be granted twice")
        assert caught.value.code == "conversation_busy"
        with conversation_lock(engine, 42, timeout=0.2):  # other conversation: independent
            pass
    with conversation_lock(engine, 41, timeout=0.5):  # free again after release
        pass


def test_lock_survives_commits_inside_the_body_and_is_gone_afterwards(engine: Engine) -> None:
    with conversation_lock(engine, 44):
        with Session(engine) as work:
            work.execute(text("SELECT 1"))
            work.commit()
            work.execute(text("SELECT 1"))
            work.commit()
        with pytest.raises(LockTimeoutError), conversation_lock(engine, 44, timeout=0.1):
            pass
    assert advisory_locks(engine) == 0

    with pytest.raises(RuntimeError, match="boom"), conversation_lock(engine, 44, timeout=0.5):
        raise RuntimeError("boom")
    assert advisory_locks(engine) == 0


def test_employee_quota_lock_lasts_until_the_transaction_ends(engine: Engine) -> None:
    with Session(engine) as one, Session(engine) as two:
        lock_employee_quota(one, 7)
        two.execute(text("SET LOCAL lock_timeout = '200ms'"))
        with pytest.raises(OperationalError):
            lock_employee_quota(two, 7)
        two.rollback()
        two.execute(text("SET LOCAL lock_timeout = '200ms'"))
        lock_employee_quota(two, 8)  # another employee is not blocked
        two.rollback()
        one.commit()  # releases employee 7
        two.execute(text("SET LOCAL lock_timeout = '200ms'"))
        lock_employee_quota(two, 7)
        two.rollback()
