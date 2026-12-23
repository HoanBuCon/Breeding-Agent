"""What IT staff do to a ticket on the desk (FR-TKT-05, FR-TKT-09): claim, assign, move, triage,
change status, link a duplicate, add a note.

Every write goes through ``PolicyEngine.check`` (rule SEC-03) like every other service and
returns a ``ServiceResult``. Services never commit.
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.errors import DomainError, InvalidInputError, NotFoundError
from helpdesk.models.enums import (
    TERMINAL_TICKET_STATUSES,
    AssignedGroup,
    EmployeeRole,
    Priority,
    TicketEventType,
    TicketStatus,
)
from helpdesk.models.itsm import Ticket
from helpdesk.models.org import Employee
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.desk import ticket_queue, ticket_views
from helpdesk.services.requests import catalog, catalog_state
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView
from helpdesk.services.tickets import filing, history, sla, transitions

MAX_NOTE_CHARS = filing.MAX_TEXT_CHARS
# Read by the requester, so it never names the other ticket.
DUPLICATE_NOTE = "Ticket được đóng vì trùng với một yêu cầu khác đã được ghi nhận."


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
    ticket = ticket_views.ticket_by_number(session, number, lock=True)
    action = Action(type=action_type, ticket_id=ticket.id if ticket is not None else None)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        return audit.deny(session, clock, ctx, action.type, decision, audit.on_ticket(ticket))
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
    audit.succeed(
        session,
        clock,
        ctx,
        action.type,
        decision,
        audit.on_ticket(ticket),
        details={"ticket_number": ticket.number, **details},
    )
    return ServiceResult(decision, history.ticket_data(ticket))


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
    actor = ticket_queue.require_staff(ctx)
    if ticket.assignee_id not in (None, actor):
        raise DomainError("already_assigned", "Ticket đã có người nhận xử lý.")
    changed = ticket.assignee_id is None
    if changed:
        _assign(session, ctx, ticket, session.get_one(Employee, actor), clock)
    return _succeed(session, ctx, clock, ticket, action, decision, {"changed": changed})


def _assign(
    session: Session, ctx: ActionContext, ticket: Ticket, assignee: Employee, clock: Clock
) -> None:
    now = clock.now()
    ticket.assignee_id = assignee.id
    ticket.updated_at = now
    history.add_event(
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
    actor = ticket_queue.require_staff(ctx)
    if ticket.assignee_id not in (None, actor) and ctx.role != EmployeeRole.IT_ADMIN.value:
        raise DomainError("already_assigned", "Ticket đã có người nhận xử lý.")
    assignee = session.scalars(
        ticket_queue.assignable_staff(Employee.code == employee_code)
    ).first()
    if assignee is None:
        raise InvalidInputError(
            "invalid_assignee", "Người được giao không phải nhân viên IT hợp lệ."
        )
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
    filing.check_text(reason, "lý do", filing.MAX_REASON_CHARS)
    opened = _open_for_desk(
        session, ctx, number, ActionType.CHANGE_TICKET_GROUP, policy=policy, clock=clock
    )
    if isinstance(opened, ServiceResult):
        return opened
    ticket, action, decision = opened
    if TicketStatus(ticket.status) in TERMINAL_TICKET_STATUSES:
        raise DomainError("ticket_not_open", "Ticket đã kết thúc nên không chuyển nhóm được.")
    actor = ticket_queue.require_staff(ctx)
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
    history.add_event(session, ctx, ticket, TicketEventType.ASSIGNED, now, change)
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
        history.add_event(
            session,
            ctx,
            ticket,
            TicketEventType.PRIORITY_CHANGED,
            now,
            {"from": previous, "to": priority.value},
        )
    ticket.priority_confirmed = True
    session.flush()  # change_status reloads the row and would drop these unsaved changes
    transitions.change_status(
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
    transitions.change_status(session, ctx, ticket, to, clock=clock, note=_clean(note))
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
        return audit.deny(session, clock, ctx, action.type, decision, audit.on_ticket(ticket))
    if ticket is None:
        raise NotFoundError("ticket_not_found", "Không tìm thấy ticket.")
    parent = found.get(wanted)
    if parent is None:
        raise NotFoundError("parent_ticket_not_found", f"Không tìm thấy ticket {wanted}.")
    if parent.id == ticket.id:
        raise InvalidInputError("invalid_parent_ticket", "Ticket không thể trùng với chính nó.")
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
    if ticket_views.duplicates_of(session, ticket):
        raise DomainError(
            "ticket_has_duplicates", "Ticket này đang có ticket trùng nên không thể đánh dấu trùng."
        )

    now = clock.now()
    ticket.parent_ticket_id = parent.id
    parent.updated_at = now
    session.flush()  # change_status reloads the row and would drop these unsaved changes
    transitions.change_status(
        session, ctx, ticket, TicketStatus.CANCELLED, clock=clock, public_note=DUPLICATE_NOTE
    )
    # The requester never reads these: each side names a ticket that may be another's.
    for row, payload in (
        (ticket, {"parent_number": parent.number}),
        (parent, {"duplicate_number": ticket.number}),
    ):
        history.add_event(session, ctx, row, TicketEventType.LINKED, now, payload)
    catalog_state.follow_ticket(session, ticket, clock)
    return _succeed(session, ctx, clock, ticket, action, decision, {"parent_number": parent.number})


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
        raise InvalidInputError("invalid_note", "Ghi chú không được để trống.")
    opened = _open_for_desk(
        session, ctx, number, ActionType.ADD_TICKET_NOTE, policy=policy, clock=clock
    )
    if isinstance(opened, ServiceResult):
        return opened
    ticket, action, decision = opened
    now = clock.now()
    ticket.updated_at = now
    history.add_event(session, ctx, ticket, TicketEventType.COMMENT, now, {"text": cleaned})
    return _succeed(session, ctx, clock, ticket, action, decision, {"length": len(cleaned)})


def _clean(note: str | None) -> str | None:
    """The trimmed note, None when blank; DomainError when too long."""
    if note is None or not note.strip():
        return None
    cleaned = note.strip()
    if len(cleaned) > MAX_NOTE_CHARS:
        raise InvalidInputError("invalid_note", f"Ghi chú dài quá {MAX_NOTE_CHARS} ký tự.")
    return cleaned
