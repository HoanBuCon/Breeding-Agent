"""Reads what changed in the external ticket system and applies it (FR-INT-05).

As in ``push``, no transaction is open while the other side is called. The cursor is the time of
the newest change read, by the clock of the other side; it moves only after every page was read,
and each query goes back ``CURSOR_OVERLAP`` from it. A ticket that could not be applied is marked
to be read again by itself, so the cursor moving past it loses nothing.
"""

import logging
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from helpdesk.core.clock import Clock
from helpdesk.core.config import PolicyMode
from helpdesk.core.errors import DomainError
from helpdesk.core.integrations import (
    Assignee,
    ExternalTicket,
    SinkDataError,
    TemporarySinkError,
    TicketSink,
    UnreachableSinkError,
)
from helpdesk.models.enums import STAFF_ROLES, EmploymentStatus
from helpdesk.models.org import Account, Employee
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.integration import records
from helpdesk.services.integration.apply import Application, Reading

PULL_JOB_NAME = "ticket_pull"
CURSOR_OVERLAP = timedelta(minutes=2)
# How often an open ticket is read although it shows no change.
RECHECK_INTERVAL = timedelta(hours=1)
MAX_CONSECUTIVE_FAILURES = 3
_REQUEST_ID = "ticket-sync"

logger = logging.getLogger(__name__)


def pull_changes(
    session_factory: sessionmaker[Session],
    clock: Clock,
    sink: TicketSink,
    policy: PolicyEngine,
    ensure_lock: Callable[[], None],
    *,
    policy_mode: PolicyMode = "enforce",
    everything: bool = False,
) -> None:
    """Apply what changed over there to the tickets copied from here; other tickets are ignored.
    Raises ``UnreachableSinkError`` when the system itself cannot be used, and then the cursor
    stays. ``everything`` reads all tickets whatever the cursor says."""
    with session_factory() as session:
        job = records.job_state(session, PULL_JOB_NAME)
        cursor = job.cursor if job else None
    since = None if everything or cursor is None else cursor - CURSOR_OVERLAP
    changes = sink.changes_since(since)
    listed = {ticket.id: ticket for ticket in changes.tickets}
    with session_factory() as session:
        targets = records.linked_tickets(session, {*listed, *changes.unreadable})
        targets |= records.tickets_to_read_again(session, clock.now(), RECHECK_INTERVAL)

    ctx = ActionContext(channel="system", policy_mode=policy_mode, request_id=_REQUEST_ID)
    failures_in_a_row = 0
    for ticket_id, external_id in sorted(targets.items()):
        try:
            reading = _read(session_factory, sink, ticket_id, external_id, listed.get(external_id))
            ensure_lock()
            with session_factory() as session:
                Application(
                    session, ctx, sink, policy=policy, clock=clock, ticket_id=ticket_id
                ).run(reading)
                session.commit()
            failures_in_a_row = 0
        except UnreachableSinkError:
            raise
        except TemporarySinkError as error:
            _mark_failed(session_factory, ticket_id, error.message)
            failures_in_a_row += 1
            if failures_in_a_row >= MAX_CONSECUTIVE_FAILURES:
                raise UnreachableSinkError(error.message) from error
        except SinkDataError as error:
            _mark_failed(session_factory, ticket_id, error.message)
        except DomainError as error:
            if error.code == "worker_lock_lost":
                raise
            _mark_failed(session_factory, ticket_id, error.message)
        except Exception as error:
            # One ticket that trips a defect must not stop the others; the trace is in the log.
            logger.exception("ticket %s: change not applied", ticket_id)
            _mark_failed(session_factory, ticket_id, type(error).__name__)

    newest = max((ticket.modified_at for ticket in changes.tickets), default=None)
    if newest is not None and (cursor is None or newest > cursor):
        with session_factory() as session:
            records.save_job_state(session, PULL_JOB_NAME, started_at=clock.now(), cursor=newest)
            session.commit()


def _mark_failed(session_factory: sessionmaker[Session], ticket_id: int, error: str) -> None:
    logger.warning("ticket %s: change not applied: %s", ticket_id, error)
    with session_factory() as session:
        records.save_sync(session, ticket_id, pull_error=error, checked_at=None)
        session.commit()


def _read(
    session_factory: sessionmaker[Session],
    sink: TicketSink,
    ticket_id: int,
    external_id: str,
    listed: ExternalTicket | None,
) -> Reading:
    remote = listed or sink.read(external_id)
    if remote is None or remote.is_deleted:
        return Reading(remote)
    comments = tuple(sink.public_comments(external_id))
    with session_factory() as session:
        row = records.sync_row(session, ticket_id)
        seen = dict(row.seen) if row else {}
    if [person.id for person in remote.assignees] == seen.get("assignees", []):
        return Reading(remote, comments, assignee_name=seen.get("assignee_name"))
    assignee_id, name = _match_assignee(session_factory, sink, remote.assignees)
    return Reading(remote, comments, assignee_id, name)


def _match_assignee(
    session_factory: sessionmaker[Session], sink: TicketSink, assignees: tuple[Assignee, ...]
) -> tuple[int | None, str | None]:
    """The first assignee who is certainly a member of IT staff here, matched as a requester is
    matched when sent: the same login, and no other registration number."""
    for person in assignees:
        account = sink.account_of(person.id)
        if account is None:
            continue
        with session_factory() as session:
            found = session.execute(
                select(Employee.id, Employee.code)
                .join(Account, Account.employee_id == Employee.id)
                .where(
                    func.lower(Account.username) == account.username.lower(),
                    Employee.role.in_(STAFF_ROLES),
                    Employee.employment_status == EmploymentStatus.ACTIVE.value,
                )
            ).all()
        if len(found) == 1 and account.registration_code in (None, found[0].code):
            return found[0].id, person.name
    return None, assignees[0].name if assignees else None
