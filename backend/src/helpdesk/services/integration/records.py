"""The bookkeeping of the ticket sync: which tickets are due, what is known of each, what needs
a second look and how the jobs went. These rows describe the copy, not the business, so no rule
decides about them.

Writers here never commit.
"""

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, case, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from helpdesk.core.integrations import ExternalFields, ExternalTicket, RemoteValues
from helpdesk.models.enums import FINAL_TICKET_STATUSES, SyncConflictKind, SyncState
from helpdesk.models.integration import (
    TicketCommentSync,
    TicketSync,
    TicketSyncConflict,
    WorkerJobState,
)
from helpdesk.models.itsm import Ticket, TicketEvent

_LATEST_EVENTS = (
    select(TicketEvent.ticket_id, func.max(TicketEvent.id).label("event_id"))
    .group_by(TicketEvent.ticket_id)
    .subquery()
)
_HAS_NEWS: ColumnElement[bool] = _LATEST_EVENTS.c.event_id > TicketSync.last_event_id
# Nothing more happens to these until somebody asks for a retry.
HELD_STATES = (SyncState.CONFLICT.value, SyncState.SKIPPED.value)

# What a ticket is waiting for, counting those never looked at and those changed since.
EFFECTIVE_STATE: ColumnElement[str] = case(
    (TicketSync.id.is_(None), SyncState.PENDING.value),
    (
        and_(TicketSync.pull_error.is_not(None), TicketSync.state.not_in(HELD_STATES)),
        SyncState.FAILED.value,
    ),
    (and_(TicketSync.state == SyncState.SYNCED.value, _HAS_NEWS), SyncState.PENDING.value),
    else_=TicketSync.state,
)


def with_sync[*Ts](query: Select[*Ts]) -> Select[*Ts]:
    """Join a query over tickets with their sync row and latest event."""
    return query.outerjoin(TicketSync, TicketSync.ticket_id == Ticket.id).outerjoin(
        _LATEST_EVENTS, _LATEST_EVENTS.c.ticket_id == Ticket.id
    )


def due_ticket_ids(session: Session, now: datetime) -> list[int]:
    """Oldest first. A failed ticket comes back when it changed, a conflict only by a retry."""
    waiting = and_(
        TicketSync.state == SyncState.PENDING.value,
        or_(TicketSync.next_attempt_at.is_(None), TicketSync.next_attempt_at <= now),
    )
    changed = and_(
        TicketSync.state.in_([SyncState.SYNCED.value, SyncState.FAILED.value]), _HAS_NEWS
    )
    requester_due = and_(
        TicketSync.state == SyncState.SYNCED.value, TicketSync.requester_check_at <= now
    )
    query = with_sync(select(Ticket.id)).where(
        or_(TicketSync.id.is_(None), waiting, changed, requester_due)
    )
    return list(session.scalars(query.order_by(Ticket.id)))


def adopt_arrived(
    snapshot: ExternalFields, sending: ExternalFields, sent: RemoteValues, remote: ExternalTicket
) -> None:
    """A write cut off before it was confirmed did arrive if the other side holds what was being
    sent: that is then what both sides last agreed on."""
    for name in ("status", "priority"):
        if name in sending and getattr(sent, name) == getattr(remote, name):
            snapshot[name] = sending[name]


def sync_row(session: Session, ticket_id: int, *, lock: bool = False) -> TicketSync | None:
    query = select(TicketSync).where(TicketSync.ticket_id == ticket_id)
    return session.scalars(query.with_for_update() if lock else query).first()


def linked_tickets(session: Session, external_ids: set[str]) -> dict[int, str]:
    """``ticket id: external id`` of the tickets of ours among these external ones."""
    rows = session.execute(
        select(TicketSync.ticket_id, TicketSync.external_id).where(
            TicketSync.external_id.in_(external_ids), TicketSync.state.not_in(HELD_STATES)
        )
    )
    return {ticket_id: external_id for ticket_id, external_id in rows if external_id}


def tickets_to_read_again(session: Session, now: datetime, interval: timedelta) -> dict[int, str]:
    """Copied tickets to read although the list of changes may not show them: those marked for it
    and the open ones not read for ``interval``, which finds tickets removed for good."""
    still_open = Ticket.status.not_in([s.value for s in FINAL_TICKET_STATUSES])
    rows = session.execute(
        select(TicketSync.ticket_id, TicketSync.external_id)
        .join(Ticket, Ticket.id == TicketSync.ticket_id)
        .where(
            TicketSync.external_id.is_not(None),
            TicketSync.state.not_in(HELD_STATES),
            or_(
                TicketSync.checked_at.is_(None),
                and_(still_open, TicketSync.checked_at <= now - interval),
            ),
        )
    )
    return {ticket_id: external_id for ticket_id, external_id in rows if external_id}


def add_conflict(
    session: Session,
    ticket_id: int,
    kind: SyncConflictKind,
    now: datetime,
    *,
    core_value: str | None = None,
    external_value: str | None = None,
) -> None:
    session.add(
        TicketSyncConflict(
            ticket_id=ticket_id,
            kind=kind.value,
            core_value=core_value,
            external_value=external_value,
            created_at=now,
        )
    )
    session.flush()


def save_sync(session: Session, ticket_id: int, **values: Any) -> None:
    """Create or change the sync row of a ticket."""
    statement = pg_insert(TicketSync).values(ticket_id=ticket_id, **values)
    session.execute(
        statement.on_conflict_do_update(index_elements=[TicketSync.ticket_id], set_=values)
    )


def add_comment_link(
    session: Session, ticket_id: int, event_id: int, external_comment_id: str, now: datetime
) -> None:
    session.add(
        TicketCommentSync(
            ticket_id=ticket_id,
            event_id=event_id,
            external_comment_id=external_comment_id,
            created_at=now,
        )
    )
    session.flush()


def linked_event_ids(session: Session, ticket_id: int) -> set[int]:
    return set(
        session.scalars(
            select(TicketCommentSync.event_id).where(TicketCommentSync.ticket_id == ticket_id)
        )
    )


def known_comment_ids(session: Session, external_comment_ids: list[str]) -> set[str]:
    return set(
        session.scalars(
            select(TicketCommentSync.external_comment_id).where(
                TicketCommentSync.external_comment_id.in_(external_comment_ids)
            )
        )
    )


def job_state(session: Session, name: str) -> WorkerJobState | None:
    return session.scalars(select(WorkerJobState).where(WorkerJobState.name == name)).first()


def save_job_state(session: Session, name: str, **values: Any) -> None:
    statement = pg_insert(WorkerJobState).values(name=name, **values)
    session.execute(
        statement.on_conflict_do_update(index_elements=[WorkerJobState.name], set_=values)
    )
