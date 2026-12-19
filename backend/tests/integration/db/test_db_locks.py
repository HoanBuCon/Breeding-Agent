"""Advisory locks of ADR-017 item 4."""

import threading
import time
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from helpdesk.core.config import Settings
from helpdesk.core.db import (
    LOCK_NS_CONVERSATION,
    LOCK_NS_EMPLOYEE_QUOTA,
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


def test_lock_is_released_when_the_body_raises(engine: Engine) -> None:
    with pytest.raises(RuntimeError, match="boom"), conversation_lock(engine, 43):
        raise RuntimeError("boom")
    with conversation_lock(engine, 43, timeout=0.5):
        pass
    assert advisory_locks(engine) == 0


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


def test_pooled_connection_is_clean_after_release(engine: Engine) -> None:
    # pool_size=2, max_overflow=0: the same connections are reused over and over
    for _ in range(4):
        with conversation_lock(engine, 45):
            pass
    assert advisory_locks(engine) == 0
    with conversation_lock(engine, 45, timeout=0.5):
        pass


def test_blocking_acquire_waits_for_the_holder(engine: Engine) -> None:
    holding, release = threading.Event(), threading.Event()

    def holder() -> None:
        with conversation_lock(engine, 46):
            holding.set()
            release.wait(5)

    thread = threading.Thread(target=holder)
    thread.start()
    assert holding.wait(5)
    threading.Timer(0.3, release.set).start()
    started = time.monotonic()
    with conversation_lock(engine, 46):  # no timeout: waits
        waited = time.monotonic() - started
    thread.join(5)
    assert waited >= 0.2


def test_ids_outside_the_int4_range_are_refused(engine: Engine) -> None:
    with pytest.raises(ValueError, match="conversation id"), conversation_lock(engine, 2**31):
        pass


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


def test_namespaces_are_separate(engine: Engine) -> None:
    assert LOCK_NS_CONVERSATION != LOCK_NS_EMPLOYEE_QUOTA
    with Session(engine) as quota:
        lock_employee_quota(quota, 9)
        with conversation_lock(engine, 9, timeout=0.2):  # same number, other namespace
            pass
        quota.rollback()
