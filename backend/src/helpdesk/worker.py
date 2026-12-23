"""The background process (FR-PLT-05): repeats its jobs while it holds the worker lock, so that
only one worker on a database does any work."""

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from helpdesk.core.config import Settings
from helpdesk.core.db import WorkerLock
from helpdesk.core.errors import DomainError

CYCLE_SECONDS = 30.0

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WorkerJob:
    name: str
    run: Callable[[], None]


class WorkerBusyError(DomainError):
    def __init__(self) -> None:
        super().__init__("worker_busy", "Một worker khác đang chạy trên CSDL này.")


class WorkerLockLostError(DomainError):
    def __init__(self) -> None:
        super().__init__("worker_lock_lost", "Mất khóa worker giữa chừng, chưa làm hết việc.")


def configured_jobs(_settings: Settings) -> list[WorkerJob]:
    """The jobs the selected integrations need. The default systems need none."""
    return []


class Worker:
    """``check_ready`` raises when this process must not work on the database; it is asked before
    the first attempt and again every time the lock is taken. ``wait`` sleeps between cycles."""

    def __init__(
        self,
        engine: Engine,
        jobs: Sequence[WorkerJob],
        *,
        check_ready: Callable[[], None],
        wait: Callable[[float], None] = time.sleep,
    ) -> None:
        self._lock = WorkerLock(engine)
        self._jobs = tuple(jobs)
        self._check_ready = check_ready
        self._wait = wait

    def run_once(self) -> list[str]:
        """One cycle; returns the names of the jobs that failed. Raises ``WorkerBusyError`` when
        another worker holds the lock and ``WorkerLockLostError`` when it is lost on the way."""
        self._check_ready()
        try:
            if not self._lock.try_acquire():
                raise WorkerBusyError
            self._check_ready()
            failed = self._run_cycle()
            if failed is None:
                raise WorkerLockLostError
            return failed
        finally:
            self._lock.release()

    def run_forever(self) -> None:
        """Work until interrupted. Waits for the lock while another worker holds it, and takes it
        again after the database connection was lost."""
        self._check_ready()
        holding = False
        waiting_reported = False
        try:
            while True:
                try:
                    if not holding and self._lock.try_acquire():
                        self._check_ready()
                        holding, waiting_reported = True, False
                        logger.info("worker lock taken")
                    if holding:
                        holding = self._run_cycle() is not None
                    elif not waiting_reported:
                        waiting_reported = True
                        logger.info("another worker holds the lock, waiting")
                except SQLAlchemyError:
                    logger.exception("worker cannot use the database")
                    self._lock.release()
                    holding = False
                self._wait(CYCLE_SECONDS)
        finally:
            self._lock.release()

    def _run_cycle(self) -> list[str] | None:
        """Names of the failed jobs, or None when the lock is gone. It is confirmed before every
        job: a lost connection releases it and another worker may already be working."""
        failed: list[str] = []
        for job in self._jobs:
            if not self._lock.is_held():
                logger.warning("worker lock lost, not working until it is taken again")
                self._lock.release()
                return None
            try:
                job.run()
            except Exception:
                logger.exception("worker job failed", extra={"job": job.name})
                failed.append(job.name)
        if not self._lock.is_held():
            self._lock.release()
            return None
        return failed
