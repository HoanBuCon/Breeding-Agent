"""One cycle of the ticket sync, the single job of the worker: what changed over there is read
first, then what changed here is sent (INTEGRATION_SRS 3.4). When reading fails nothing is sent,
so this side never writes over a change it has not seen.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from helpdesk.core.clock import Clock
from helpdesk.core.config import PolicyMode
from helpdesk.core.errors import DomainError
from helpdesk.core.integrations import TicketSink
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.integration import records
from helpdesk.services.integration.pull import pull_changes
from helpdesk.services.integration.push import push_tickets

JOB_NAME = "ticket_sync"


def sync_tickets(
    session_factory: sessionmaker[Session],
    clock: Clock,
    sink: TicketSink,
    policy: PolicyEngine,
    ensure_lock: Callable[[], None],
    *,
    policy_mode: PolicyMode = "enforce",
) -> None:
    with recorded_run(session_factory, clock):
        sink.begin_cycle()
        pull_changes(session_factory, clock, sink, policy, ensure_lock, policy_mode=policy_mode)
        push_tickets(session_factory, clock, sink, ensure_lock)


@contextmanager
def recorded_run(session_factory: sessionmaker[Session], clock: Clock) -> Iterator[None]:
    def record(**values: Any) -> None:
        with session_factory() as session:
            records.save_job_state(session, JOB_NAME, **values)
            session.commit()

    started = clock.now()
    record(started_at=started, finished_at=None)
    try:
        yield
    except Exception as error:
        message = error.message if isinstance(error, DomainError) else type(error).__name__
        record(started_at=started, finished_at=clock.now(), error=message)
        raise
    record(started_at=started, finished_at=clock.now(), error=None)
