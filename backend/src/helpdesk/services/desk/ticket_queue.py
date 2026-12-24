"""What IT staff read on the ticket desk (FR-TKT-05): the queue, one ticket, the colleagues a
ticket can go to. Raises ``ForbiddenError`` for anyone else.

The text written by the agent (``agent_summary``) is always shown apart from what the server
knows (``requester_verification``), see FR-AGT-12.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import ColumnElement, Select, func, or_, select
from sqlalchemy.orm import Session, aliased

from helpdesk.core.clock import Clock
from helpdesk.core.config import TicketDesk
from helpdesk.core.errors import ForbiddenError, NotFoundError
from helpdesk.models.enums import (
    FINAL_TICKET_STATUSES,
    STAFF_ROLES,
    AccountStatus,
    AssignedGroup,
    EmploymentStatus,
    IdentityProvider,
    Priority,
    TicketStatus,
)
from helpdesk.models.integration import IntegrationState, TicketSync
from helpdesk.models.itsm import Ticket
from helpdesk.models.org import Account, Employee
from helpdesk.policy.context import ActionContext
from helpdesk.services.conversation import trace
from helpdesk.services.desk import ticket_views
from helpdesk.services.paging import MAX_PAGE_SIZE, SortOrder
from helpdesk.services.state_view import stored_ticket_desk
from helpdesk.services.tickets import transitions


class DeskTicketSort(StrEnum):
    NUMBER = "number"
    SUBJECT = "subject"
    STATUS = "status"
    PRIORITY = "priority"
    SLA_RESOLVE_DUE = "sla_resolve_due"
    UPDATED_AT = "updated_at"


def require_staff(ctx: ActionContext) -> int:
    if ctx.actor_employee_id is None or ctx.role not in STAFF_ROLES:
        raise ForbiddenError("staff_only", "Chỉ nhân viên IT mới xem được cổng IT.")
    return ctx.actor_employee_id


def queue(
    session: Session,
    ctx: ActionContext,
    *,
    clock: Clock,
    statuses: tuple[TicketStatus, ...] = (),
    priority: Priority | None = None,
    group: AssignedGroup | None = None,
    text: str | None = None,
    mine: bool = False,
    sort: DeskTicketSort | None = None,
    order: SortOrder = SortOrder.ASC,
    limit: int = MAX_PAGE_SIZE,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    """The IT queue and the number of tickets that match, most urgent first (priority, then the
    resolution deadline) unless ``sort`` and ``order`` say otherwise. Requester and assignee come
    with the same query, so a page costs two statements whatever its size. Without ``statuses``
    every ticket not yet closed, rejected or cancelled.
    ``text`` matches part of the number or the subject, ignoring case, and is never a pattern;
    ``mine`` keeps the tickets assigned to the caller."""
    staff_id = require_staff(ctx)
    wanted = statuses or tuple(s for s in TicketStatus if s not in FINAL_TICKET_STATUSES)
    conditions: list[ColumnElement[bool]] = [Ticket.status.in_([s.value for s in wanted])]
    if priority is not None:
        conditions.append(Ticket.priority == priority.value)
    if group is not None:
        conditions.append(Ticket.assigned_group == group.value)
    if mine:
        conditions.append(Ticket.assignee_id == staff_id)
    if text is not None and text.strip():
        part = text.strip()
        conditions.append(
            or_(
                Ticket.number.icontains(part, autoescape=True),
                Ticket.subject.icontains(part, autoescape=True),
            )
        )
    total = session.execute(
        select(func.count()).select_from(Ticket).where(*conditions)
    ).scalar_one()
    requester = aliased(Employee)
    assignee = aliased(Employee)
    rows = session.execute(
        select(
            Ticket,
            requester.code,
            requester.full_name,
            assignee.code,
            assignee.full_name,
        )
        .outerjoin(requester, requester.id == Ticket.requester_id)
        .outerjoin(assignee, assignee.id == Ticket.assignee_id)
        .where(*conditions)
        .order_by(
            *ticket_views.ordering(
                sort, order, (Ticket.priority, Ticket.sla_resolve_due, Ticket.id)
            )
        )
        .limit(min(limit, MAX_PAGE_SIZE))
        .offset(offset)
    )
    now = clock.now()
    return [
        {
            **ticket_views.summary(ticket, now),
            "requester_code": requester_code,
            "requester_name": requester_name,
            "assignee_code": assignee_code,
            "assignee_name": assignee_name,
        }
        for ticket, requester_code, requester_name, assignee_code, assignee_name in rows
    ], total


def _with_people(session: Session, ticket: Ticket, now: datetime) -> dict[str, Any]:
    """The summary of one ticket with who asked and who handles it (two lookups, for a detail)."""
    requester = session.get(Employee, ticket.requester_id) if ticket.requester_id else None
    assignee = session.get(Employee, ticket.assignee_id) if ticket.assignee_id else None
    return {
        **ticket_views.summary(ticket, now),
        "requester_code": requester.code if requester else None,
        "requester_name": requester.full_name if requester else None,
        "assignee_code": assignee.code if assignee else None,
        "assignee_name": assignee.full_name if assignee else None,
    }


def ticket_detail(
    session: Session, ctx: ActionContext, number: str, *, clock: Clock
) -> dict[str, Any]:
    """Everything IT sees: both texts of the ticket, how sure the server is who asked, the notes."""
    require_staff(ctx)
    ticket = ticket_views.ticket_by_number(session, number)
    if ticket is None:
        raise NotFoundError("ticket_not_found", "Không tìm thấy ticket.")
    parent = ticket_views.parent_of(session, ticket)
    desk_here = stored_ticket_desk(session) == TicketDesk.CORE.value
    external_url, external_assignee = (
        _external_side(session, ticket) if not desk_here else (None,) * 2
    )
    return {
        **_with_people(session, ticket, clock.now()),
        "description": ticket.description,
        "agent_summary": ticket.agent_summary,
        "requester_messages": trace.requester_messages(session, ticket, until=ticket.created_at),
        "requester_verification": ticket.requester_verification,
        "impact": ticket.impact,
        "urgency": ticket.urgency,
        "priority_confirmed": ticket.priority_confirmed,
        "channel": ticket.channel,
        "sla_response_due": ticket.sla_response_due,
        "sla_paused_since": ticket.sla_paused_since,
        "reopen_count": ticket.reopen_count,
        "next_statuses": next_statuses(TicketStatus(ticket.status)) if desk_here else [],
        "external_url": external_url,
        "external_assignee_name": external_assignee,
        "parent_number": parent.number if parent else None,
        "duplicate_numbers": ticket_views.duplicates_of(session, ticket),
        "events": ticket_views.events_of(session, ticket),
    }


def _external_side(session: Session, ticket: Ticket) -> tuple[str | None, str | None]:
    """Where the ticket is over there and who handles it there, as last read."""
    found = session.execute(
        select(TicketSync.external_url, TicketSync.seen).where(TicketSync.ticket_id == ticket.id)
    ).one_or_none()
    return (None, None) if found is None else (found[0], found[1].get("assignee_name"))


def assignable_staff(*conditions: ColumnElement[bool]) -> Select[Employee]:
    """IT staff who can log in: employed, with an active account that has a password, which an
    external account system keeps itself."""
    kept_elsewhere = (
        select(IntegrationState.identity_provider).scalar_subquery()
        != IdentityProvider.SIMULATED.value
    )
    return (
        select(Employee)
        .join(Account, Account.employee_id == Employee.id)
        .where(
            Employee.role.in_(STAFF_ROLES),
            Employee.employment_status == EmploymentStatus.ACTIVE.value,
            Account.status == AccountStatus.ACTIVE.value,
            or_(Account.password_hash.is_not(None), kept_elsewhere),
            *conditions,
        )
    )


def list_staff(session: Session, ctx: ActionContext) -> list[dict[str, Any]]:
    """The IT staff a ticket can be given to, by name."""
    require_staff(ctx)
    rows = session.scalars(assignable_staff().order_by(Employee.full_name, Employee.id))
    return [{"code": row.code, "name": row.full_name, "role": row.role} for row in rows]


def next_statuses(current: TicketStatus) -> list[TicketStatus]:
    """The statuses ``change_ticket_status`` accepts from ``current``; the desk offers no other."""
    if current == TicketStatus.PENDING_APPROVAL:
        return []
    moves = transitions.TRANSITIONS[current]
    if current == TicketStatus.NEW:
        moves = moves - {TicketStatus.TRIAGED}
    return [status for status in TicketStatus if status in moves]
