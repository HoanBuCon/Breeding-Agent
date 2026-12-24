"""The background process (FR-PLT-05): repeats its jobs while it holds the worker lock, so that
only one worker on a database does any work."""

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from helpdesk.core.clock import Clock
from helpdesk.core.config import Settings, TicketDesk
from helpdesk.core.db import WorkerLock
from helpdesk.core.directory import DirectoryAdapter
from helpdesk.core.errors import DomainError
from helpdesk.core.rng import Rng, SystemRng
from helpdesk.integrations.glpi import GlpiTicketSink
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.integration.cycle import JOB_NAME, sync_tickets
from helpdesk.services.integration.external_expiry import remove_expired_access
from helpdesk.services.integration.identity_operations import IdentityOperations
from helpdesk.services.integration.reconcile import reconcile

CYCLE_SECONDS = 30.0
IDENTITY_JOB_NAME = "identity_operations"
RECONCILE_JOB_NAME = "access_reconciliation"
RECONCILE_INTERVAL = timedelta(minutes=10)  # FR-IDP-12
EXPIRY_JOB_NAME = "access_expiry"
EXPIRY_INTERVAL = timedelta(minutes=10)  # FR-ACCESS-05

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WorkerJob:
    """``run`` gets a function that raises ``WorkerLockLostError`` when the lock is gone; a job
    calls it right before it creates anything outside this database."""

    name: str
    run: Callable[[Callable[[], None]], None]


class WorkerBusyError(DomainError):
    def __init__(self) -> None:
        super().__init__("worker_busy", "Một worker khác đang chạy trên CSDL này.")


class WorkerLockLostError(DomainError):
    def __init__(self) -> None:
        super().__init__("worker_lock_lost", "Mất khóa worker giữa chừng, chưa làm hết việc.")


def configured_jobs(
    settings: Settings,
    session_factory: sessionmaker[Session],
    clock: Clock,
    *,
    directory: DirectoryAdapter | None = None,
    rng: Rng | None = None,
) -> list[WorkerJob]:
    """The jobs the selected integrations need. The default systems need none. ``directory`` is
    the adapter of an external account system, whose unfinished operations are taken up."""
    jobs = []
    if directory is not None:
        policy = PolicyEngine(clock)
        identity = IdentityOperations(session_factory, clock, rng or SystemRng(), policy, directory)

        def expire(ensure_lock: Callable[[], None]) -> None:
            remove_expired_access(
                session_factory,
                clock,
                identity,
                policy,
                ensure_lock,
                policy_mode=settings.policy_mode,
            )

        def find_unexplained(ensure_lock: Callable[[], None]) -> None:
            reconcile(session_factory, clock, directory, ensure_lock)

        jobs.append(WorkerJob(IDENTITY_JOB_NAME, identity.work))
        jobs.append(_periodic(EXPIRY_JOB_NAME, expire, EXPIRY_INTERVAL, clock))
        jobs.append(_periodic(RECONCILE_JOB_NAME, find_unexplained, RECONCILE_INTERVAL, clock))
    if settings.ticket_desk is TicketDesk.GLPI:
        jobs.append(_ticket_sync_job(settings, session_factory, clock))
    return jobs


def _periodic(
    name: str, job: Callable[[Callable[[], None]], None], interval: timedelta, clock: Clock
) -> WorkerJob:
    """On the first cycle of a worker, then every ``interval``; a failure is tried again on the
    next cycle."""
    due: datetime | None = None

    def run(ensure_lock: Callable[[], None]) -> None:
        nonlocal due
        if due is not None and clock.now() < due:
            return
        job(ensure_lock)
        due = clock.now() + interval

    return WorkerJob(name, run)


def _ticket_sync_job(
    settings: Settings, session_factory: sessionmaker[Session], clock: Clock
) -> WorkerJob:
    sink = GlpiTicketSink(settings)
    policy = PolicyEngine(clock)

    def sync(ensure_lock: Callable[[], None]) -> None:
        sync_tickets(
            session_factory,
            clock,
            sink,
            policy,
            ensure_lock,
            policy_mode=settings.policy_mode,
        )

    return WorkerJob(JOB_NAME, sync)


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

    def _ensure_lock(self) -> None:
        if not self._lock.is_held():
            raise WorkerLockLostError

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
                job.run(self._ensure_lock)
            except WorkerLockLostError:
                logger.warning("worker lock lost during a job", extra={"job": job.name})
                self._lock.release()
                return None
            except Exception:
                logger.exception("worker job failed", extra={"job": job.name})
                failed.append(job.name)
        if not self._lock.is_held():
            self._lock.release()
            return None
        return failed
