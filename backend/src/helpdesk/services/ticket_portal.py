"""Tickets on the portal: the requester's own view and the IT ticket desk (FR-TKT-05, FR-TKT-09).

Reads of the desk raise ``ForbiddenError`` for anyone who is not IT staff; the writes go through
``PolicyEngine.check`` (rule SEC-03) like every other service and return a ``ServiceResult``.
Services never commit.

A requester sees the status history of their own ticket but not the internal notes of IT. The
text written by the agent (``agent_summary``) is always shown apart from what the server knows
(``requester_verification``), see FR-AGT-12.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import ColumnElement, SQLColumnExpression, case, func, or_, select
from sqlalchemy.orm import Session, aliased

from helpdesk.core.clock import Clock
from helpdesk.core.errors import DomainError, ForbiddenError, NotFoundError
from helpdesk.models.enums import (
    TERMINAL_TICKET_STATUSES,
    AccountStatus,
    AssignedGroup,
    AuditOutcome,
    EmployeeRole,
    EmploymentStatus,
    Priority,
    TicketEventType,
    TicketStatus,
)
from helpdesk.models.itsm import Ticket, TicketEvent
from helpdesk.models.org import Account, Employee
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.policy.rules.sec_03_staff_only import STAFF_ROLES
from helpdesk.services import audit, catalog, catalog_state, sla, ticket_lifecycle, tickets, trace
from helpdesk.services.paging import MAX_PAGE_SIZE, SortOrder
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView

MAX_NOTE_CHARS = tickets.MAX_TEXT_CHARS
# Read by the requester, so it never names the other ticket.
DUPLICATE_NOTE = "Ticket được đóng vì trùng với một yêu cầu khác đã được ghi nhận."

_CLOSED_FOR_DESK = (TicketStatus.CLOSED, TicketStatus.REJECTED, TicketStatus.CANCELLED)
# Events a requester may read; notes and handoff summaries are for IT.
_REQUESTER_EVENTS = (
    TicketEventType.CREATED,
    TicketEventType.STATUS_CHANGED,
    TicketEventType.APPROVAL_REQUESTED,
    TicketEventType.APPROVAL_DECIDED,
    TicketEventType.REOPENED,
    TicketEventType.AUTO_CLOSED,
    TicketEventType.LINKED,
)


class MyTicketSort(StrEnum):
    NUMBER = "number"
    SUBJECT = "subject"
    STATUS = "status"
    PRIORITY = "priority"
    UPDATED_AT = "updated_at"


class DeskTicketSort(StrEnum):
    NUMBER = "number"
    SUBJECT = "subject"
    STATUS = "status"
    PRIORITY = "priority"
    SLA_RESOLVE_DUE = "sla_resolve_due"
    UPDATED_AT = "updated_at"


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


def _ordering(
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


def _require_staff(ctx: ActionContext) -> int:
    if ctx.actor_employee_id is None or ctx.role not in STAFF_ROLES:
        raise ForbiddenError("staff_only", "Chỉ nhân viên IT mới xem được cổng IT.")
    return ctx.actor_employee_id


def _ticket_by_number(session: Session, number: str, *, lock: bool = False) -> Ticket | None:
    query = select(Ticket).where(Ticket.number == number)
    return session.scalars(query.with_for_update() if lock else query).first()


# Payload fields a requester may read, per event type. Notes and anything not listed stay with IT:
# the payload of ``status_changed`` also carries the note IT wrote for the change.
_REQUESTER_PAYLOAD_FIELDS: dict[str, tuple[str, ...]] = {
    TicketEventType.CREATED.value: ("status", "priority"),
    TicketEventType.STATUS_CHANGED.value: ("from", "to", "public_note"),
    TicketEventType.APPROVAL_REQUESTED.value: ("approval_number", "public_note"),
    TicketEventType.APPROVAL_DECIDED.value: ("approval_number", "outcome", "rejection_reason"),
    TicketEventType.REOPENED.value: ("reason",),
    TicketEventType.LINKED.value: ("public_note",),
}


def _event_view(event: TicketEvent, *, for_requester: bool = False) -> dict[str, Any]:
    payload = event.payload
    if for_requester:
        allowed = _REQUESTER_PAYLOAD_FIELDS.get(event.event_type, ())
        payload = {key: value for key, value in payload.items() if key in allowed}
    return {
        "event_type": event.event_type,
        "actor_type": event.actor_type,
        "actor_id": event.actor_id,
        "payload": payload,
        "created_at": event.created_at,
    }


def _events_of(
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


def _summary(ticket: Ticket, now: datetime) -> dict[str, Any]:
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
        "sla_breached": tickets.is_breached(ticket, now),
        "sla_resolve_due": ticket.sla_resolve_due,
        "created_at": ticket.created_at,
        "updated_at": ticket.updated_at,
    }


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
        .order_by(*_ordering(sort, order, (Ticket.created_at.desc(), Ticket.id.desc())))
        .limit(min(limit, MAX_PAGE_SIZE))
        .offset(offset)
    )
    now = clock.now()
    return [_summary(row, now) for row in rows], total


def my_ticket_detail(
    session: Session, ctx: ActionContext, number: str, *, clock: Clock
) -> dict[str, Any]:
    """One ticket of the logged-in requester; any other number is reported as not found."""
    ticket = _ticket_by_number(session, number)
    if (
        ticket is None
        or ctx.actor_employee_id is None
        or ticket.requester_id != ctx.actor_employee_id
    ):
        raise NotFoundError("ticket_not_found", "Không tìm thấy ticket.")
    parent = _parent_of(session, ticket)
    own_parent = parent is not None and parent.requester_id == ticket.requester_id
    return {
        **_summary(ticket, clock.now()),
        "duplicate_of": parent.number if parent is not None and own_parent else None,
        "reopen_until": ticket_lifecycle.reopen_until(ticket),
        "can_cancel": ticket_lifecycle.can_cancel(ticket),
        "description": ticket.description,
        "requester_verification": ticket.requester_verification,
        "agent_summary": ticket.agent_summary,
        "events": _events_of(session, ticket, _REQUESTER_EVENTS, for_requester=True),
    }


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
    staff_id = _require_staff(ctx)
    wanted = statuses or tuple(s for s in TicketStatus if s not in _CLOSED_FOR_DESK)
    conditions: list[ColumnElement[bool]] = [Ticket.status.in_([s.value for s in wanted])]
    if priority is not None:
        conditions.append(Ticket.priority == priority.value)
    if group is not None:
        conditions.append(Ticket.assigned_group == group.value)
    if mine:
        conditions.append(Ticket.assignee_id == staff_id)
    if text is not None and text.strip():
        pattern = f"%{_escape_like(text.strip())}%"
        conditions.append(
            or_(
                Ticket.number.ilike(pattern, escape=_LIKE_ESCAPE),
                Ticket.subject.ilike(pattern, escape=_LIKE_ESCAPE),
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
        .order_by(*_ordering(sort, order, (Ticket.priority, Ticket.sla_resolve_due, Ticket.id)))
        .limit(min(limit, MAX_PAGE_SIZE))
        .offset(offset)
    )
    now = clock.now()
    return [
        {
            **_summary(ticket, now),
            "requester_code": requester_code,
            "requester_name": requester_name,
            "assignee_code": assignee_code,
            "assignee_name": assignee_name,
        }
        for ticket, requester_code, requester_name, assignee_code, assignee_name in rows
    ], total


_LIKE_ESCAPE = "\\"


def _escape_like(text: str) -> str:
    """``text`` as literal characters inside a LIKE pattern."""
    return (
        text.replace(_LIKE_ESCAPE, _LIKE_ESCAPE * 2)
        .replace("%", _LIKE_ESCAPE + "%")
        .replace("_", _LIKE_ESCAPE + "_")
    )


def _with_people(session: Session, ticket: Ticket, now: datetime) -> dict[str, Any]:
    """The summary of one ticket with who asked and who handles it (two lookups, for a detail)."""
    requester = session.get(Employee, ticket.requester_id) if ticket.requester_id else None
    assignee = session.get(Employee, ticket.assignee_id) if ticket.assignee_id else None
    return {
        **_summary(ticket, now),
        "requester_code": requester.code if requester else None,
        "requester_name": requester.full_name if requester else None,
        "assignee_code": assignee.code if assignee else None,
        "assignee_name": assignee.full_name if assignee else None,
    }


def ticket_detail(
    session: Session, ctx: ActionContext, number: str, *, clock: Clock
) -> dict[str, Any]:
    """Everything IT sees: both texts of the ticket, how sure the server is who asked, the notes."""
    _require_staff(ctx)
    ticket = _ticket_by_number(session, number)
    if ticket is None:
        raise NotFoundError("ticket_not_found", "Không tìm thấy ticket.")
    parent = _parent_of(session, ticket)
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
        "next_statuses": next_statuses(TicketStatus(ticket.status)),
        "parent_number": parent.number if parent else None,
        "duplicate_numbers": _duplicates_of(session, ticket),
        "events": _events_of(session, ticket),
    }


def _deny(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    action: Action,
    decision: Decision,
    ticket: Ticket | None,
) -> ServiceResult:
    audit.record(
        session,
        clock,
        ctx,
        action=action.type.value,
        target_type="ticket",
        target_id=ticket.id if ticket is not None else None,
        outcome=AuditOutcome.DENIED,
        decision=decision,
        ticket_id=ticket.id if ticket is not None else None,
    )
    return ServiceResult(decision)


def _open_for_desk(
    session: Session,
    ctx: ActionContext,
    number: str,
    action_type: ActionType,
    *,
    policy: PolicyEngine,
    clock: Clock,
) -> tuple[Ticket, Action, Decision] | ServiceResult:
    """Lock the ticket and ask the policy. A refusal comes back as a result, already audited."""
    ticket = _ticket_by_number(session, number, lock=True)
    action = Action(type=action_type, ticket_id=ticket.id if ticket is not None else None)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        return _deny(session, ctx, clock, action, decision, ticket)
    if ticket is None:
        raise NotFoundError("ticket_not_found", "Không tìm thấy ticket.")
    return ticket, action, decision


def _succeed(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    ticket: Ticket,
    action: Action,
    decision: Decision,
    details: dict[str, Any],
) -> ServiceResult:
    audit.record(
        session,
        clock,
        ctx,
        action=action.type.value,
        target_type="ticket",
        target_id=ticket.id,
        outcome=AuditOutcome.SUCCESS,
        decision=decision,
        details={"ticket_number": ticket.number, **details},
        ticket_id=ticket.id,
    )
    return ServiceResult(decision, tickets.ticket_data(ticket))


def _require_open(ticket: Ticket) -> None:
    if TicketStatus(ticket.status) in TERMINAL_TICKET_STATUSES:
        raise DomainError(
            "ticket_not_open", "Ticket đã kết thúc nên không đổi người xử lý được nữa."
        )


def claim_ticket(
    session: Session, ctx: ActionContext, number: str, *, policy: PolicyEngine, clock: Clock
) -> ServiceResult:
    """The staff member takes an open ticket. Taking one held by a colleague is refused; taking
    their own again changes nothing."""
    opened = _open_for_desk(
        session, ctx, number, ActionType.CLAIM_TICKET, policy=policy, clock=clock
    )
    if isinstance(opened, ServiceResult):
        return opened
    ticket, action, decision = opened
    _require_open(ticket)
    actor = _require_staff(ctx)
    if ticket.assignee_id not in (None, actor):
        raise DomainError("already_assigned", "Ticket đã có người nhận xử lý.")
    changed = ticket.assignee_id is None
    if changed:
        _assign(session, ctx, ticket, session.get_one(Employee, actor), clock)
    return _succeed(session, ctx, clock, ticket, action, decision, {"changed": changed})


def _assignable_staff(*conditions: ColumnElement[bool]):
    """IT staff who can log in: employed, with an active account that has a password."""
    return (
        select(Employee)
        .join(Account, Account.employee_id == Employee.id)
        .where(
            Employee.role.in_(STAFF_ROLES),
            Employee.employment_status == EmploymentStatus.ACTIVE.value,
            Account.status == AccountStatus.ACTIVE.value,
            Account.password_hash.is_not(None),
            *conditions,
        )
    )


def list_staff(session: Session, ctx: ActionContext) -> list[dict[str, Any]]:
    """The IT staff a ticket can be given to, by name."""
    _require_staff(ctx)
    rows = session.scalars(_assignable_staff().order_by(Employee.full_name, Employee.id))
    return [{"code": row.code, "name": row.full_name, "role": row.role} for row in rows]


def _assign(
    session: Session, ctx: ActionContext, ticket: Ticket, assignee: Employee, clock: Clock
) -> None:
    now = clock.now()
    ticket.assignee_id = assignee.id
    ticket.updated_at = now
    tickets.add_event(
        session,
        ctx,
        ticket,
        TicketEventType.ASSIGNED,
        now,
        {
            "assignee_id": assignee.id,
            "assignee_code": assignee.code,
            "assignee_name": assignee.full_name,
        },
    )


def assign_ticket(
    session: Session,
    ctx: ActionContext,
    number: str,
    employee_code: str,
    *,
    policy: PolicyEngine,
    clock: Clock,
) -> ServiceResult:
    """Give an open ticket to a member of IT staff. Anyone in IT may give a ticket nobody holds
    or one they hold themselves; moving one held by a colleague is for ``it_admin``. Giving it
    to the holder changes nothing. A code that is unknown, not IT staff or no longer active is
    refused with the same message."""
    opened = _open_for_desk(
        session, ctx, number, ActionType.ASSIGN_TICKET, policy=policy, clock=clock
    )
    if isinstance(opened, ServiceResult):
        return opened
    ticket, action, decision = opened
    _require_open(ticket)
    actor = _require_staff(ctx)
    if ticket.assignee_id not in (None, actor) and ctx.role != EmployeeRole.IT_ADMIN.value:
        raise DomainError("already_assigned", "Ticket đã có người nhận xử lý.")
    assignee = session.scalars(_assignable_staff(Employee.code == employee_code)).first()
    if assignee is None:
        raise DomainError("invalid_assignee", "Người được giao không phải nhân viên IT hợp lệ.")
    changed = ticket.assignee_id != assignee.id
    if changed:
        _assign(session, ctx, ticket, assignee, clock)
    return _succeed(
        session,
        ctx,
        clock,
        ticket,
        action,
        decision,
        {"changed": changed, "assignee_code": assignee.code},
    )


def change_group(
    session: Session,
    ctx: ActionContext,
    number: str,
    group: AssignedGroup,
    reason: str,
    *,
    policy: PolicyEngine,
    clock: Clock,
) -> ServiceResult:
    """Hand an open ticket to another group (FR-TKT-02, WORKFLOWS 3.1). Who belongs to a group
    is not modelled, so the ticket is left without an assignee. Who may move a held ticket is as
    for ``assign_ticket``. Leaving L1 marks the ticket escalated."""
    tickets.check_text(reason, "lý do", tickets.MAX_REASON_CHARS)
    opened = _open_for_desk(
        session, ctx, number, ActionType.CHANGE_TICKET_GROUP, policy=policy, clock=clock
    )
    if isinstance(opened, ServiceResult):
        return opened
    ticket, action, decision = opened
    if TicketStatus(ticket.status) in TERMINAL_TICKET_STATUSES:
        raise DomainError("ticket_not_open", "Ticket đã kết thúc nên không chuyển nhóm được.")
    actor = _require_staff(ctx)
    if ticket.assignee_id not in (None, actor) and ctx.role != EmployeeRole.IT_ADMIN.value:
        raise DomainError("already_assigned", "Ticket đã có người nhận xử lý.")
    previous = ticket.assigned_group
    if previous == group.value:
        raise DomainError("same_group", "Ticket đang thuộc nhóm này.")
    now = clock.now()
    ticket.assigned_group = group.value
    ticket.assignee_id = None
    ticket.escalated = ticket.escalated or group != AssignedGroup.L1
    ticket.updated_at = now
    change = {"from_group": previous, "to_group": group.value, "reason": reason.strip()}
    tickets.add_event(session, ctx, ticket, TicketEventType.ASSIGNED, now, change)
    return _succeed(session, ctx, clock, ticket, action, decision, change)


def triage_ticket(
    session: Session,
    ctx: ActionContext,
    number: str,
    *,
    priority: Priority | None,
    note: str | None,
    policy: PolicyEngine,
    clock: Clock,
) -> ServiceResult:
    """FR-TKT-09: ``new`` to ``triaged`` with the priority confirmed (``priority`` None) or
    corrected. A correction moves the SLA deadlines, counted again from the creation time; the
    ticket is still new, so no pause has to be carried over."""
    opened = _open_for_desk(
        session, ctx, number, ActionType.TRIAGE_TICKET, policy=policy, clock=clock
    )
    if isinstance(opened, ServiceResult):
        return opened
    ticket, action, decision = opened
    if ticket.status != TicketStatus.NEW.value:
        raise DomainError("ticket_not_new", "Chỉ phân loại được ticket đang ở trạng thái mới.")
    now = clock.now()
    previous = ticket.priority
    if priority is not None and priority.value != previous:
        ticket.priority = priority.value
        ticket.sla_response_due, ticket.sla_resolve_due = sla.initial_deadlines(
            ticket.created_at, priority
        )
        tickets.add_event(
            session,
            ctx,
            ticket,
            TicketEventType.PRIORITY_CHANGED,
            now,
            {"from": previous, "to": priority.value},
        )
    ticket.priority_confirmed = True
    session.flush()  # change_status reloads the row and would drop these unsaved changes
    tickets.change_status(
        session, ctx, ticket, TicketStatus.TRIAGED, clock=clock, note=_clean(note)
    )
    return _succeed(
        session,
        ctx,
        clock,
        ticket,
        action,
        decision,
        {"priority_from": previous, "priority_to": ticket.priority},
    )


def next_statuses(current: TicketStatus) -> list[TicketStatus]:
    """The statuses ``change_ticket_status`` accepts from ``current``; the desk offers no other."""
    if current == TicketStatus.PENDING_APPROVAL:
        return []
    moves = tickets.TRANSITIONS[current]
    if current == TicketStatus.NEW:
        moves = moves - {TicketStatus.TRIAGED}
    return [status for status in TicketStatus if status in moves]


def change_ticket_status(
    session: Session,
    ctx: ActionContext,
    number: str,
    to: TicketStatus,
    *,
    note: str | None,
    policy: PolicyEngine,
    clock: Clock,
) -> ServiceResult:
    """A staff status change, including closing. Two moves are kept out of it: ``new`` to
    ``triaged`` is ``triage_ticket`` (the priority must be confirmed), and a ticket waiting for
    an approval moves only through that approval."""
    opened = _open_for_desk(
        session, ctx, number, ActionType.CHANGE_TICKET_STATUS, policy=policy, clock=clock
    )
    if isinstance(opened, ServiceResult):
        return opened
    ticket, action, decision = opened
    current = TicketStatus(ticket.status)
    if current == TicketStatus.PENDING_APPROVAL:
        raise DomainError(
            "ticket_awaiting_approval", "Ticket đang chờ phê duyệt, chỉ người duyệt mới xử lý được."
        )
    if current == TicketStatus.NEW and to == TicketStatus.TRIAGED:
        raise DomainError(
            "use_triage", "Chuyển ticket mới sang đã phân loại bằng thao tác phân loại."
        )
    tickets.change_status(session, ctx, ticket, to, clock=clock, note=_clean(note))
    catalog_state.follow_ticket(session, ticket, clock)
    if current == TicketStatus.RESOLVED and to == TicketStatus.TRIAGED:
        catalog.restore_after_reopen(session, ctx, ticket, policy=policy, clock=clock)
    return _succeed(
        session, ctx, clock, ticket, action, decision, {"from": current.value, "to": to.value}
    )


def link_duplicate(
    session: Session,
    ctx: ActionContext,
    number: str,
    parent_number: str,
    *,
    policy: PolicyEngine,
    clock: Clock,
) -> ServiceResult:
    """FR-TKT-09: close ``number`` as a duplicate of an open ticket. Duplicates do not chain: the
    parent is not a duplicate itself and a ticket that has duplicates cannot become one."""
    wanted = parent_number.strip().upper()
    # One statement locks both rows in id order, so two links never wait for each other in a cycle.
    locked = session.scalars(
        select(Ticket)
        .where(Ticket.number.in_((number, wanted)))
        .order_by(Ticket.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    found = {row.number: row for row in locked}
    ticket = found.get(number)
    action = Action(
        type=ActionType.LINK_DUPLICATE_TICKET, ticket_id=ticket.id if ticket is not None else None
    )
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        return _deny(session, ctx, clock, action, decision, ticket)
    if ticket is None:
        raise NotFoundError("ticket_not_found", "Không tìm thấy ticket.")
    parent = found.get(wanted)
    if parent is None:
        raise NotFoundError("parent_ticket_not_found", f"Không tìm thấy ticket {wanted}.")
    if parent.id == ticket.id:
        raise DomainError("invalid_parent_ticket", "Ticket không thể trùng với chính nó.")
    if ticket.status == TicketStatus.PENDING_APPROVAL.value:
        raise DomainError(
            "ticket_awaiting_approval", "Ticket đang chờ phê duyệt, chỉ người duyệt mới xử lý được."
        )
    if parent.parent_ticket_id is not None:
        raise DomainError(
            "parent_is_duplicate",
            f"{wanted} đã là ticket trùng. Hãy liên kết tới ticket gốc của nó.",
        )
    if TicketStatus(parent.status) in TERMINAL_TICKET_STATUSES:
        raise DomainError(
            "parent_ticket_not_open", f"{wanted} không còn mở nên không liên kết được."
        )
    if _duplicates_of(session, ticket):
        raise DomainError(
            "ticket_has_duplicates", "Ticket này đang có ticket trùng nên không thể đánh dấu trùng."
        )

    now = clock.now()
    ticket.parent_ticket_id = parent.id
    parent.updated_at = now
    session.flush()  # change_status reloads the row and would drop these unsaved changes
    tickets.change_status(
        session, ctx, ticket, TicketStatus.CANCELLED, clock=clock, public_note=DUPLICATE_NOTE
    )
    # The requester never reads these: each side names a ticket that may be another's.
    for row, payload in (
        (ticket, {"parent_number": parent.number}),
        (parent, {"duplicate_number": ticket.number}),
    ):
        tickets.add_event(session, ctx, row, TicketEventType.LINKED, now, payload)
    catalog_state.follow_ticket(session, ticket, clock)
    return _succeed(session, ctx, clock, ticket, action, decision, {"parent_number": parent.number})


def _duplicates_of(session: Session, ticket: Ticket) -> list[str]:
    return list(
        session.scalars(
            select(Ticket.number).where(Ticket.parent_ticket_id == ticket.id).order_by(Ticket.id)
        )
    )


def _parent_of(session: Session, ticket: Ticket) -> Ticket | None:
    if ticket.parent_ticket_id is None:
        return None
    return session.get_one(Ticket, ticket.parent_ticket_id)


def add_ticket_note(
    session: Session,
    ctx: ActionContext,
    number: str,
    text: str,
    *,
    policy: PolicyEngine,
    clock: Clock,
) -> ServiceResult:
    """An internal note, also the place for a manual identity check of IT_ADMIN (URD 3.6). The
    requester does not see it."""
    cleaned = _clean(text)
    if cleaned is None:
        raise DomainError("invalid_note", "Ghi chú không được để trống.")
    opened = _open_for_desk(
        session, ctx, number, ActionType.ADD_TICKET_NOTE, policy=policy, clock=clock
    )
    if isinstance(opened, ServiceResult):
        return opened
    ticket, action, decision = opened
    now = clock.now()
    ticket.updated_at = now
    tickets.add_event(session, ctx, ticket, TicketEventType.COMMENT, now, {"text": cleaned})
    return _succeed(session, ctx, clock, ticket, action, decision, {"length": len(cleaned)})


def _clean(note: str | None) -> str | None:
    """The trimmed note, None when blank; DomainError when too long."""
    if note is None or not note.strip():
        return None
    cleaned = note.strip()
    if len(cleaned) > MAX_NOTE_CHARS:
        raise DomainError("invalid_note", f"Ghi chú dài quá {MAX_NOTE_CHARS} ký tự.")
    return cleaned
