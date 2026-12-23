"""The tickets of the logged-in employee (FR-TKT-05). A requester sees the status history of
their own ticket but not the internal notes of IT.
"""

from enum import StrEnum
from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.errors import NotFoundError
from helpdesk.models.enums import TicketEventType, TicketStatus
from helpdesk.models.itsm import Ticket
from helpdesk.policy.context import ActionContext
from helpdesk.services.desk import ticket_lifecycle, ticket_reply, ticket_views
from helpdesk.services.paging import MAX_PAGE_SIZE, SortOrder

# Events a requester may read; notes and handoff summaries are for IT.
_REQUESTER_EVENTS = (
    TicketEventType.CREATED,
    TicketEventType.STATUS_CHANGED,
    TicketEventType.APPROVAL_REQUESTED,
    TicketEventType.APPROVAL_DECIDED,
    TicketEventType.REOPENED,
    TicketEventType.AUTO_CLOSED,
    TicketEventType.LINKED,
    TicketEventType.EXTERNAL_COMMENT,
    TicketEventType.REQUESTER_REPLY,
)


class MyTicketSort(StrEnum):
    NUMBER = "number"
    SUBJECT = "subject"
    STATUS = "status"
    PRIORITY = "priority"
    UPDATED_AT = "updated_at"


def my_tickets(
    session: Session,
    ctx: ActionContext,
    *,
    clock: Clock,
    status: TicketStatus | None = None,
    sort: MyTicketSort | None = None,
    order: SortOrder = SortOrder.ASC,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    """Tickets whose requester is the logged-in employee and how many match: newest first, or
    by ``sort`` and ``order``."""
    requester = ctx.actor_employee_id
    if requester is None:
        return [], 0
    conditions: list[ColumnElement[bool]] = [Ticket.requester_id == requester]
    if status is not None:
        conditions.append(Ticket.status == status.value)
    total = session.execute(
        select(func.count()).select_from(Ticket).where(*conditions)
    ).scalar_one()
    rows = session.scalars(
        select(Ticket)
        .where(*conditions)
        .order_by(*ticket_views.ordering(sort, order, (Ticket.created_at.desc(), Ticket.id.desc())))
        .limit(min(limit, MAX_PAGE_SIZE))
        .offset(offset)
    )
    now = clock.now()
    return [ticket_views.summary(row, now) for row in rows], total


def my_ticket_detail(
    session: Session, ctx: ActionContext, number: str, *, clock: Clock
) -> dict[str, Any]:
    """One ticket of the logged-in requester; any other number is reported as not found."""
    ticket = ticket_views.ticket_by_number(session, number)
    if (
        ticket is None
        or ctx.actor_employee_id is None
        or ticket.requester_id != ctx.actor_employee_id
    ):
        raise NotFoundError("ticket_not_found", "Không tìm thấy ticket.")
    parent = ticket_views.parent_of(session, ticket)
    own_parent = parent is not None and parent.requester_id == ticket.requester_id
    return {
        **ticket_views.summary(ticket, clock.now()),
        "duplicate_of": parent.number if parent is not None and own_parent else None,
        "reopen_until": ticket_lifecycle.reopen_until(ticket),
        "can_cancel": ticket_lifecycle.can_cancel(ticket),
        "can_reply": ticket_reply.can_reply(ticket.status),
        "description": ticket.description,
        "requester_verification": ticket.requester_verification,
        "agent_summary": ticket.agent_summary,
        "events": ticket_views.events_of(session, ticket, _REQUESTER_EVENTS, for_requester=True),
    }
