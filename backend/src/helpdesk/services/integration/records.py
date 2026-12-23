"""The bookkeeping of the ticket sync: which tickets are due, what is known of each and how the
jobs went. These rows describe the copy, not the business, so no rule decides about them.

Writers here never commit.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, case, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from helpdesk.models.enums import SyncState
from helpdesk.models.integration import TicketCommentSync, TicketSync, WorkerJobState
from helpdesk.models.itsm import Ticket, TicketEvent

_LATEST_EVENTS = (
    select(TicketEvent.ticket_id, func.max(TicketEvent.id).label("event_id"))
    .group_by(TicketEvent.ticket_id)
    .subquery()
)
_HAS_NEWS: ColumnElement[bool] = _LATEST_EVENTS.c.event_id > TicketSync.last_event_id

# What a ticket is waiting for, counting those never looked at and those changed since.
EFFECTIVE_STATE: ColumnElement[str] = case(
    (TicketSync.id.is_(None), SyncState.PENDING.value),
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


def sync_row(session: Session, ticket_id: int) -> TicketSync | None:
    return session.scalars(select(TicketSync).where(TicketSync.ticket_id == ticket_id)).first()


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


def job_state(session: Session, name: str) -> WorkerJobState | None:
    return session.scalars(select(WorkerJobState).where(WorkerJobState.name == name)).first()


def save_job_state(session: Session, name: str, **values: Any) -> None:
    statement = pg_insert(WorkerJobState).values(name=name, **values)
    session.execute(
        statement.on_conflict_do_update(index_elements=[WorkerJobState.name], set_=values)
    )
