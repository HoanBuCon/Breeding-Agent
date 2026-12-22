"""State of a catalogue request and how it follows its ticket and approval (ERD 2.3, invariant 14).

This module owns the transitions of ``catalog_requests``; ``services/catalog.py`` and the
``fulfil_catalog_item`` approval action both go through ``move``.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.errors import DomainError
from helpdesk.models.catalog import CatalogRequest
from helpdesk.models.enums import CatalogRequestStatus, TicketEventType, TicketStatus
from helpdesk.models.itsm import Ticket, TicketEvent

_C = CatalogRequestStatus
_T = TicketStatus

# Set on the status event of an automatic resolution: which request it cancelled.
CANCELLED_REQUEST_KEY = "cancelled_catalog_request_id"

TRANSITIONS: dict[CatalogRequestStatus, frozenset[CatalogRequestStatus]] = {
    _C.PENDING_APPROVAL: frozenset({_C.QUEUED, _C.REJECTED, _C.CANCELLED}),
    _C.QUEUED: frozenset({_C.FULFILLED, _C.CANCELLED}),
    _C.FULFILLED: frozenset(),
    _C.REJECTED: frozenset(),
    # Only for the reopen of a ticket whose automatic resolution cancelled the request.
    _C.CANCELLED: frozenset({_C.QUEUED}),
}

# Invariant 14: the tickets a request in each status may have. Execution failure leaves the
# request queued with its ticket in the L1 queue, for IT to carry out by hand. A request whose
# ticket resolved for lack of a reply is cancelled; reopening the ticket queues it again unless
# that would break BR-10, in which case it stays cancelled.
CONSISTENT_TICKET_STATUSES: dict[CatalogRequestStatus, frozenset[TicketStatus]] = {
    _C.PENDING_APPROVAL: frozenset({_T.PENDING_APPROVAL}),
    _C.QUEUED: frozenset({_T.TRIAGED, _T.IN_PROGRESS, _T.PENDING_USER}),
    _C.FULFILLED: frozenset({_T.RESOLVED, _T.CLOSED}),
    _C.REJECTED: frozenset({_T.REJECTED}),
    _C.CANCELLED: frozenset(
        {_T.CANCELLED, _T.RESOLVED, _T.CLOSED, _T.TRIAGED, _T.IN_PROGRESS, _T.PENDING_USER}
    ),
}


def move(session: Session, request: CatalogRequest, to: CatalogRequestStatus, clock: Clock) -> None:
    current = CatalogRequestStatus(request.status)
    if to not in TRANSITIONS[current]:
        raise DomainError(
            "invalid_catalog_transition",
            f"Không thể chuyển yêu cầu từ trạng thái '{current.value}' sang '{to.value}'.",
        )
    request.status = to.value
    request.updated_at = clock.now()
    session.flush()


_REQUEST_AFTER_TICKET = {_T.RESOLVED: _C.FULFILLED, _T.CANCELLED: _C.CANCELLED}


def follow_ticket(session: Session, ticket: Ticket, clock: Clock) -> None:
    """After IT resolves or cancels a ticket, end the queued request behind it (invariant 14)."""
    to = _REQUEST_AFTER_TICKET.get(TicketStatus(ticket.status))
    if to is not None:
        _end_queued(session, ticket, to, clock)


def cancel_undelivered(session: Session, ticket: Ticket, clock: Clock) -> None:
    """For a ticket that resolves without anyone delivering: nothing was fulfilled."""
    _end_queued(session, ticket, _C.CANCELLED, clock)


def queued_request_of(session: Session, ticket: Ticket) -> CatalogRequest | None:
    return session.scalars(
        select(CatalogRequest).where(
            CatalogRequest.ticket_id == ticket.id, CatalogRequest.status == _C.QUEUED.value
        )
    ).first()


def request_cancelled_by_last_resolution(session: Session, ticket: Ticket) -> CatalogRequest | None:
    """The request that the ticket's latest resolution cancelled by itself; None after any other
    resolution. Call it right after a reopen: such a request is still cancelled then."""
    changes = session.scalars(
        select(TicketEvent)
        .where(
            TicketEvent.ticket_id == ticket.id,
            TicketEvent.event_type == TicketEventType.STATUS_CHANGED.value,
            TicketEvent.payload["to"].astext == _T.RESOLVED.value,
        )
        .order_by(TicketEvent.id.desc())
        .limit(1)
    ).first()
    if changes is None or CANCELLED_REQUEST_KEY not in changes.payload:
        return None
    return session.get_one(CatalogRequest, changes.payload[CANCELLED_REQUEST_KEY])


def _end_queued(session: Session, ticket: Ticket, to: CatalogRequestStatus, clock: Clock) -> None:
    request = queued_request_of(session, ticket)
    if request is not None:
        move(session, request, to, clock)
