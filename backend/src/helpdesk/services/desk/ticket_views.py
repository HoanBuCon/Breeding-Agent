"""What the requester view and the IT desk share: how a ticket and its events are shown and
how a list is sorted.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import SQLColumnExpression, case, func, select
from sqlalchemy.orm import Session

from helpdesk.models.enums import TicketActorType, TicketEventType, TicketStatus
from helpdesk.models.itsm import Ticket, TicketEvent
from helpdesk.services.paging import SortOrder
from helpdesk.services.tickets import transitions
from helpdesk.services.tickets.history import EXTERNAL_SOURCE, SOURCE_KEY

# What a client may sort by, spelled out column by column: the client names a key, never a column.
# Every column here is NOT NULL, so no ordering has to decide where NULLs go. Status follows the
# lifecycle (new first), not the alphabet of the stored codes.
_SORT_EXPRESSIONS: dict[str, SQLColumnExpression[Any]] = {
    "number": Ticket.number,
    "subject": func.lower(Ticket.subject),
    "status": case(
        {status.value: rank for rank, status in enumerate(TicketStatus)}, value=Ticket.status
    ),
    "priority": Ticket.priority,
    "sla_resolve_due": Ticket.sla_resolve_due,
    "updated_at": Ticket.updated_at,
}


def ordering(
    sort: StrEnum | None, order: SortOrder, default: tuple[SQLColumnExpression[Any], ...]
) -> tuple[SQLColumnExpression[Any], ...]:
    """The ORDER BY of a list: ``default`` without a key, else the key and then ``Ticket.id``, so
    that pages of equal values never overlap or skip."""
    if sort is None:
        return default
    expression = _SORT_EXPRESSIONS[sort.value]
    if order == SortOrder.DESC:
        return (expression.desc(), Ticket.id.desc())
    return (expression.asc(), Ticket.id.asc())


def ticket_by_number(session: Session, number: str, *, lock: bool = False) -> Ticket | None:
    query = select(Ticket).where(Ticket.number == number)
    return session.scalars(query.with_for_update() if lock else query).first()


# Payload fields a requester may read, per event type. Notes and anything not listed stay with IT:
# the payload of ``status_changed`` also carries the note IT wrote for the change.
_REQUESTER_PAYLOAD_FIELDS: dict[str, tuple[str, ...]] = {
    TicketEventType.CREATED.value: ("status", "priority"),
    TicketEventType.STATUS_CHANGED.value: ("from", "to", "public_note", SOURCE_KEY),
    TicketEventType.APPROVAL_REQUESTED.value: ("approval_number", "public_note"),
    TicketEventType.APPROVAL_DECIDED.value: ("approval_number", "outcome", "rejection_reason"),
    TicketEventType.REOPENED.value: ("reason", SOURCE_KEY),
    TicketEventType.LINKED.value: ("public_note",),
    # Not "author": the sign-in name of a technician over there is not the requester's to know.
    TicketEventType.EXTERNAL_COMMENT.value: ("text", "written_at"),
    TicketEventType.REQUESTER_REPLY.value: ("text",),
}


def _event_view(event: TicketEvent, *, for_requester: bool = False) -> dict[str, Any]:
    payload = event.payload
    actor_type = event.actor_type
    if for_requester:
        allowed = _REQUESTER_PAYLOAD_FIELDS.get(event.event_type, ())
        payload = {key: value for key, value in payload.items() if key in allowed}
        # The worker recorded the change, but a person in IT made it.
        if payload.get(SOURCE_KEY) == EXTERNAL_SOURCE:
            actor_type = TicketActorType.STAFF.value
    return {
        "event_type": event.event_type,
        "actor_type": actor_type,
        "actor_id": event.actor_id,
        "payload": payload,
        "created_at": event.created_at,
    }


def events_of(
    session: Session,
    ticket: Ticket,
    kinds: tuple[TicketEventType, ...] | None = None,
    *,
    for_requester: bool = False,
) -> list[dict[str, Any]]:
    query = select(TicketEvent).where(TicketEvent.ticket_id == ticket.id)
    if kinds is not None:
        query = query.where(TicketEvent.event_type.in_([k.value for k in kinds]))
    # By id: one action may stamp its events a few milliseconds out of order.
    rows = session.scalars(query.order_by(TicketEvent.id))
    views = [_event_view(row, for_requester=for_requester) for row in rows]
    if not for_requester:
        return views
    # A link names another person's ticket; only the notices written for the requester remain.
    linked = TicketEventType.LINKED.value
    return [view for view in views if view["event_type"] != linked or view["payload"]]


def summary(ticket: Ticket, now: datetime) -> dict[str, Any]:
    return {
        "number": ticket.number,
        "type": ticket.type,
        "subject": ticket.subject,
        "category": ticket.category,
        "subcategory": ticket.subcategory,
        "priority": ticket.priority,
        "status": ticket.status,
        "assigned_group": ticket.assigned_group,
        "escalated": ticket.escalated,
        "sla_breached": transitions.is_breached(ticket, now),
        "sla_resolve_due": ticket.sla_resolve_due,
        "created_at": ticket.created_at,
        "updated_at": ticket.updated_at,
    }


def duplicates_of(session: Session, ticket: Ticket) -> list[str]:
    return list(
        session.scalars(
            select(Ticket.number).where(Ticket.parent_ticket_id == ticket.id).order_by(Ticket.id)
        )
    )


def parent_of(session: Session, ticket: Ticket) -> Ticket | None:
    if ticket.parent_ticket_id is None:
        return None
    return session.get_one(Ticket, ticket.parent_ticket_id)
