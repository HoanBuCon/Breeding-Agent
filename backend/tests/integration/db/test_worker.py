"""FR-PLT-05: one worker at a time, and none that works without holding the lock."""

from collections.abc import Callable, Iterator

import pytest
from sqlalchemy import Engine, text

from helpdesk.core.config import Settings
from helpdesk.core.db import LOCK_NS_WORKER, WorkerLock, make_engine
from helpdesk.worker import (
    CYCLE_SECONDS,
    Worker,
    WorkerBusyError,
    WorkerJob,
    WorkerLockLostError,
)

pytestmark = pytest.mark.db


class Stop(KeyboardInterrupt):
    """Ends ``run_forever`` the way Ctrl+C does."""


class Waits:
    """Stands in for sleep: runs the step given for each pause, stops after the last one."""

    def __init__(self, *steps: Callable[[], object]) -> None:
        self.pauses: list[float] = []
        self._steps = list(steps)

    def __call__(self, seconds: float) -> None:
        self.pauses.append(seconds)
        if not self._steps:
            raise Stop
        self._steps.pop(0)()


def _nothing() -> None:
    pass


def _job(name: str, run: Callable[[], object]) -> WorkerJob:
    """A job that has no use for the lock check."""

    def ignoring_the_lock(_ensure_lock: Callable[[], None]) -> None:
        run()

    return WorkerJob(name, ignoring_the_lock)


@pytest.fixture
def engine(settings: Settings, test_database: str) -> Iterator[Engine]:
    engine = make_engine(settings, role="app", database=test_database)
    yield engine
    engine.dispose()


@pytest.fixture
def other(engine: Engine) -> Iterator[WorkerLock]:
    """The lock as a second worker process would hold it."""
    lock = WorkerLock(engine)
    yield lock
    lock.release()


def _is_free(engine: Engine) -> bool:
    lock = WorkerLock(engine)
    try:
        return lock.try_acquire()
    finally:
        lock.release()


def _drop_holder(settings: Settings) -> None:
    """Cut the database connection that holds the worker lock."""
    admin = make_engine(settings, role="admin", database="postgres")
    try:
        with admin.begin() as conn:
            conn.execute(
                text(
                    "SELECT pg_terminate_backend(l.pid, 5000) FROM pg_locks l "
                    "JOIN pg_database d ON d.oid = l.database WHERE l.locktype = 'advisory' "
                    "AND l.classid = :ns AND d.datname = :database"
                ),
                {"ns": LOCK_NS_WORKER, "database": settings.db_name},
            )
    finally:
        admin.dispose()


def _worker(
    engine: Engine,
    *jobs: WorkerJob,
    wait: Callable[[float], None] | None = None,
    check_ready: Callable[[], None] = _nothing,
) -> Worker:
    return Worker(engine, jobs, check_ready=check_ready, wait=wait or Waits())


def _recording(done: list[str], name: str) -> WorkerJob:
    return _job(name, lambda: done.append(name))


def test_one_cycle_runs_every_job_while_holding_the_lock(engine: Engine) -> None:
    free_during_job: list[bool] = []
    job = _job("probe", lambda: free_during_job.append(_is_free(engine)))

    assert _worker(engine, job).run_once() == []

    assert free_during_job == [False]
    assert _is_free(engine)


def test_a_failing_job_is_logged_and_does_not_stop_the_others(
    engine: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    done: list[str] = []

    def broken() -> None:
        raise RuntimeError("boom")

    failed = _worker(engine, _job("broken", broken), _recording(done, "next")).run_once()

    assert (failed, done) == (["broken"], ["next"])
    assert "boom" in caplog.text
    assert _is_free(engine)


def test_one_cycle_does_nothing_while_another_worker_runs(
    engine: Engine, other: WorkerLock
) -> None:
    done: list[str] = []
    assert other.try_acquire()

    with pytest.raises(WorkerBusyError):
        _worker(engine, _recording(done, "job")).run_once()

    assert done == []
    assert other.is_held()


def test_a_second_worker_waits_until_the_first_stops(engine: Engine, other: WorkerLock) -> None:
    done: list[str] = []
    assert other.try_acquire()
    seen: list[list[str]] = []
    waits = Waits(
        lambda: seen.append(list(done)),
        lambda: (seen.append(list(done)), other.release()),
        _nothing,
    )

    with pytest.raises(Stop):
        _worker(engine, _recording(done, "job"), wait=waits).run_forever()

    assert seen == [[], []]
    assert done == ["job", "job"]
    assert waits.pauses == [CYCLE_SECONDS] * 4
    assert _is_free(engine)


def test_a_connection_lost_during_a_cycle_stops_the_work_until_the_lock_is_back(
    settings: Settings, engine: Engine
) -> None:
    done: list[str] = []
    checks: list[bool] = []
    drops = [True]

    def cut_once() -> None:
        done.append("first")
        if drops:
            drops.pop()
            _drop_holder(settings)

    waits = Waits(_nothing)
    worker = _worker(
        engine,
        _job("first", cut_once),
        _recording(done, "second"),
        wait=waits,
        check_ready=lambda: checks.append(True),
    )

    with pytest.raises(Stop):
        worker.run_forever()

    assert done == ["first", "first", "second"]
    # Once before starting, then each time the lock was taken.
    assert len(checks) == 3


def test_a_lock_taken_over_between_cycles_is_respected(
    settings: Settings, engine: Engine, other: WorkerLock
) -> None:
    done: list[str] = []

    def take_over() -> None:
        _drop_holder(settings)
        assert other.try_acquire()

    waits = Waits(take_over, _nothing, _nothing)

    with pytest.raises(Stop):
        _worker(engine, _recording(done, "job"), wait=waits).run_forever()

    assert done == ["job"]
    assert other.is_held()


def test_a_cycle_that_lost_the_lock_is_reported(settings: Settings, engine: Engine) -> None:
    job = _job("cut", lambda: _drop_holder(settings))

    with pytest.raises(WorkerLockLostError):
        _worker(engine, job).run_once()


def test_a_database_that_cannot_be_reached_is_tried_again(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    unreachable = make_engine(settings.model_copy(update={"db_port": 1}))
    waits = Waits(_nothing)
    try:
        with pytest.raises(Stop):
            _worker(unreachable, wait=waits).run_forever()
    finally:
        unreachable.dispose()

    assert len(waits.pauses) == 2
    assert caplog.text.count("cannot use the database") == 2


@pytest.mark.parametrize("passing_checks", [0, 1])
def test_a_worker_that_is_not_ready_does_no_work(engine: Engine, passing_checks: int) -> None:
    done: list[str] = []
    remaining = [None] * passing_checks

    def check() -> None:
        if not remaining:
            raise RuntimeError("not ready")
        remaining.pop()

    with pytest.raises(RuntimeError, match="not ready"):
        _worker(engine, _recording(done, "job"), check_ready=check).run_forever()

    assert done == []
    assert _is_free(engine)
