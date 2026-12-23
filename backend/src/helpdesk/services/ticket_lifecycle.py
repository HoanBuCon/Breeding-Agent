"""End of a ticket's life: automatic closing, the requester's reopen (FR-TKT-08, UR-A6) and
the requester's cancel (FR-TKT-02).

A ``resolved`` ticket stays open for the requester for ``AUTO_CLOSE_WORKING_DAYS`` working days
(the SLA calendar). Up to the deadline the requester may reopen it; from the deadline on it is
closed by the system job. The deadline itself belongs to the closing side, so no instant is both
reopenable and closable, nor neither. Services never commit.
"""

import logging
from collections.abc import Callable
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock, local_iso
from helpdesk.core.errors import DomainError, ForbiddenError, NotFoundError
from helpdesk.models.catalog import CatalogItem, CatalogRequest
from helpdesk.models.enums import (
    AuditOutcome,
    CatalogRequestStatus,
    ConversationEventKind,
    TicketEventType,
    TicketStatus,
)
from helpdesk.models.itsm import Ticket
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import approvals, audit, catalog, catalog_state, events, sla, tickets
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView

AUTO_CLOSE_WORKING_DAYS = 3  # FR-TKT-08, decided by the project owner 2026-12-16
AUTO_CLOSE_AFTER = AUTO_CLOSE_WORKING_DAYS * sla.WORKING_DAY
NO_REPLY_WORKING_DAYS = 5  # SRS A7: no answer to a ``pending_user`` ticket
NO_REPLY_AFTER = NO_REPLY_WORKING_DAYS * sla.WORKING_DAY
NO_REPLY_NOTE = (
    f"Tự chuyển sang đã giải quyết vì chưa nhận được phản hồi sau {NO_REPLY_WORKING_DAYS} ngày "
    "làm việc. Bạn có thể mở lại ticket trong thời hạn cho phép."
)
CANCELLED_ITEM_NOTE = "Yêu cầu {item_name} đi kèm chưa được giao nên đã bị hủy."

# WORKFLOWS 3.1: the states in which nobody in IT has started working on the ticket.
CANCELLABLE_BY_REQUESTER = frozenset(
    {TicketStatus.NEW, TicketStatus.TRIAGED, TicketStatus.PENDING_APPROVAL}
)
_BEING_HANDLED = (
    "IT đang xử lý ticket này nên bạn không tự hủy được. Hãy nhắn trong khung chat để đề nghị "
    "IT dừng xử lý."
)
_ENDED = "Ticket đã kết thúc nên không hủy được. Nếu còn cần hỗ trợ, hãy tạo yêu cầu mới."
CANCEL_REFUSALS: dict[TicketStatus, str] = {
    TicketStatus.IN_PROGRESS: _BEING_HANDLED,
    TicketStatus.PENDING_USER: _BEING_HANDLED,
    TicketStatus.RESOLVED: (
        "Ticket đã được giải quyết nên không hủy được. Nếu không cần thêm gì, ticket sẽ tự đóng; "
        "nếu vấn đề vẫn còn, hãy mở lại ticket."
    ),
    TicketStatus.CLOSED: _ENDED,
    TicketStatus.REJECTED: _ENDED,
    TicketStatus.CANCELLED: _ENDED,
}
CANCEL_NOTE = "cancelled by requester"

logger = logging.getLogger(__name__)


def auto_close_deadline(resolved_at: datetime) -> datetime:
    return sla.add_working_time(resolved_at, AUTO_CLOSE_AFTER)


def unanswered_deadline(waiting_since: datetime) -> datetime:
    return sla.add_working_time(waiting_since, NO_REPLY_AFTER)


def reopen_until(ticket: Ticket) -> datetime | None:
    """Until when the requester can reopen the ticket; None unless it is ``resolved``."""
    if ticket.status != TicketStatus.RESOLVED.value or ticket.resolved_at is None:
        return None
    return auto_close_deadline(ticket.resolved_at)


def _deny(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    action: Action,
    decision: Decision,
    ticket: Ticket | None = None,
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


def _due_for_closing(session: Session, now: datetime) -> list[Ticket]:
    """Locked, oldest first. Working time never passes faster than the wall clock, so a ticket
    resolved less than ``AUTO_CLOSE_AFTER`` ago cannot be due yet. A ticket without
    ``resolved_at`` is included so that the job reports it instead of ignoring it for ever."""
    return list(
        session.scalars(
            select(Ticket)
            .where(
                Ticket.status == TicketStatus.RESOLVED.value,
                or_(Ticket.resolved_at.is_(None), Ticket.resolved_at <= now - AUTO_CLOSE_AFTER),
            )
            .order_by(Ticket.id)
            .with_for_update()
        )
    )


def _due_for_resolving(session: Session, now: datetime) -> list[Ticket]:
    """Locked, oldest first; same reasoning as ``_due_for_closing`` for the wall clock filter."""
    return list(
        session.scalars(
            select(Ticket)
            .where(
                Ticket.status == TicketStatus.PENDING_USER.value,
                or_(
                    Ticket.sla_paused_since.is_(None),
                    Ticket.sla_paused_since <= now - NO_REPLY_AFTER,
                ),
            )
            .order_by(Ticket.id)
            .with_for_update()
        )
    )


def _resolved_at(ticket: Ticket) -> datetime:
    """Set whenever the status is ``resolved`` (``change_status``, ``open_ticket``), but the
    database does not enforce it."""
    if ticket.resolved_at is None:
        raise DomainError(
            "ticket_without_resolved_at", f"Ticket {ticket.number} thiếu resolved_at."
        )
    return ticket.resolved_at


def _waiting_since(ticket: Ticket) -> datetime:
    """``change_status`` sets ``sla_paused_since`` on entering ``pending_user``."""
    if ticket.sla_paused_since is None:
        raise DomainError(
            "ticket_without_pause_start", f"Ticket {ticket.number} thiếu sla_paused_since."
        )
    return ticket.sla_paused_since


def _close_one(
    session: Session, ctx: ActionContext, ticket: Ticket, deadline: datetime, clock: Clock
) -> None:
    now = clock.now()
    resolved_at = _resolved_at(ticket)
    tickets.change_status(session, ctx, ticket, TicketStatus.CLOSED, clock=clock)
    tickets.add_event(
        session,
        ctx,
        ticket,
        TicketEventType.AUTO_CLOSED,
        now,
        {
            "resolved_at": local_iso(resolved_at),
            "deadline": local_iso(deadline),
            "after_working_days": AUTO_CLOSE_WORKING_DAYS,
        },
    )


def _resolve_one(session: Session, ctx: ActionContext, ticket: Ticket, clock: Clock) -> None:
    note = NO_REPLY_NOTE
    details = None
    request = catalog_state.queued_request_of(session, ticket)
    if request is not None:
        item = session.get_one(CatalogItem, request.item_id)
        note = f"{note} {CANCELLED_ITEM_NOTE.format(item_name=item.name)}"
        details = {catalog_state.CANCELLED_REQUEST_KEY: request.id}
    tickets.change_status(
        session,
        ctx,
        ticket,
        TicketStatus.RESOLVED,
        clock=clock,
        public_note=note,
        details=details,
    )
    catalog_state.cancel_undelivered(session, ticket, clock)


def _guard_system_job(
    session: Session, ctx: ActionContext, action: Action, policy: PolicyEngine, clock: Clock
) -> Decision | ServiceResult:
    if ctx.channel != "system":
        raise ForbiddenError("system_only", "Chỉ tác vụ hệ thống mới tự đóng ticket.")
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        return _deny(session, ctx, clock, action, decision)
    return decision


def _audit_success(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    action: Action,
    decision: Decision,
    ticket: Ticket,
) -> None:
    audit.record(
        session,
        clock,
        ctx,
        action=action.type.value,
        target_type="ticket",
        target_id=ticket.id,
        outcome=AuditOutcome.SUCCESS,
        decision=decision,
        details={"ticket_number": ticket.number},
        ticket_id=ticket.id,
    )


def _process_due(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    action: Action,
    decision: Decision,
    candidates: list[Ticket],
    step: Callable[[Ticket, datetime], bool],
) -> tuple[list[str], list[str]]:
    """Run ``step(ticket, now)`` for each candidate in its own savepoint. ``step`` returns False
    when the ticket is not due. A ticket whose step raises ``DomainError`` is logged, rolled back
    alone and reported as skipped; the rest of the batch goes on."""
    done: list[str] = []
    skipped: list[str] = []
    now = clock.now()
    for ticket in candidates:
        number = ticket.number
        try:
            with session.begin_nested():
                if not step(ticket, now):
                    continue
                _audit_success(session, ctx, clock, action, decision, ticket)
        except DomainError as error:
            logger.error(
                "ticket lifecycle step skipped for %s: %s (%s)",
                number,
                error.code,
                action.type.value,
            )
            skipped.append(number)
        else:
            done.append(number)
    return done, skipped


def _close_if_due(
    session: Session, ctx: ActionContext, clock: Clock, ticket: Ticket, now: datetime
) -> bool:
    deadline = auto_close_deadline(_resolved_at(ticket))
    if now < deadline:
        return False
    _close_one(session, ctx, ticket, deadline, clock)
    return True


def _resolve_if_due(
    session: Session, ctx: ActionContext, clock: Clock, ticket: Ticket, now: datetime
) -> bool:
    if now < unanswered_deadline(_waiting_since(ticket)):
        return False
    _resolve_one(session, ctx, ticket, clock)
    return True


def close_resolved_tickets(
    session: Session, ctx: ActionContext, *, policy: PolicyEngine, clock: Clock
) -> ServiceResult:
    """Close every ``resolved`` ticket whose deadline has come. System channel only. Running it
    again closes nothing more. ``data["closed"]`` lists the ticket numbers, ``data["skipped"]``
    those that could not be processed (logged)."""
    action = Action(type=ActionType.AUTO_CLOSE_TICKETS)
    decision = _guard_system_job(session, ctx, action, policy, clock)
    if isinstance(decision, ServiceResult):
        return decision
    closed, skipped = _process_due(
        session,
        ctx,
        clock,
        action,
        decision,
        _due_for_closing(session, clock.now()),
        lambda ticket, now: _close_if_due(session, ctx, clock, ticket, now),
    )
    return ServiceResult(decision, {"closed": closed, "skipped": skipped})


def resolve_unanswered_tickets(
    session: Session, ctx: ActionContext, *, policy: PolicyEngine, clock: Clock
) -> ServiceResult:
    """Move every ``pending_user`` ticket that has waited ``NO_REPLY_WORKING_DAYS`` working days
    for the requester to ``resolved`` (SRS A7), with a note the requester can read. Same
    contract as ``close_resolved_tickets``; ``data["resolved"]`` lists the ticket numbers."""
    action = Action(type=ActionType.AUTO_RESOLVE_TICKETS)
    decision = _guard_system_job(session, ctx, action, policy, clock)
    if isinstance(decision, ServiceResult):
        return decision
    resolved, skipped = _process_due(
        session,
        ctx,
        clock,
        action,
        decision,
        _due_for_resolving(session, clock.now()),
        lambda ticket, now: _resolve_if_due(session, ctx, clock, ticket, now),
    )
    return ServiceResult(decision, {"resolved": resolved, "skipped": skipped})


def apply_ticket_lifecycle(
    session: Session, ctx: ActionContext, *, policy: PolicyEngine, clock: Clock
) -> ServiceResult:
    """Every job without a scheduler: the approval sweep (FR-APR-04), then both automatic ticket
    moves, closing first, so that a ticket resolved for no reply in this run starts its own
    ``AUTO_CLOSE_WORKING_DAYS`` and is not closed by it; last, the overdue flag (FR-TKT-07) on
    what is still running. ``data`` has ``closed``, ``resolved``, ``overdue``, ``expired``,
    ``reassigned``, ``unrouted`` and ``skipped``."""
    sweeping = approvals.sweep_requests(session, ctx, policy=policy, clock=clock)
    if not sweeping.ok:
        return sweeping
    closing = close_resolved_tickets(session, ctx, policy=policy, clock=clock)
    if not closing.ok:
        return closing
    resolving = resolve_unanswered_tickets(session, ctx, policy=policy, clock=clock)
    if not resolving.ok:
        return resolving
    overdue = tickets.mark_overdue_tickets(session, ctx, clock=clock)
    return ServiceResult(
        resolving.decision,
        {
            "closed": closing.data["closed"],
            "resolved": resolving.data["resolved"],
            "overdue": overdue,
            **{key: sweeping.data[key] for key in ("expired", "reassigned", "unrouted")},
            "skipped": [
                *sweeping.data["skipped"],
                *closing.data["skipped"],
                *resolving.data["skipped"],
            ],
        },
    )


def _own_ticket(session: Session, ctx: ActionContext, number: str) -> Ticket:
    """The requester's own ticket, locked. Anyone else's, and anonymous callers, get not found."""
    requester = ctx.effective_employee_id
    ticket = session.scalars(
        select(Ticket).where(Ticket.number == number).with_for_update()
    ).first()
    if requester is None or ticket is None or ticket.requester_id != requester:
        raise NotFoundError("ticket_not_found", "Không tìm thấy ticket.")
    return ticket


def reopen_ticket(
    session: Session,
    ctx: ActionContext,
    number: str,
    reason: str,
    *,
    policy: PolicyEngine,
    clock: Clock,
) -> ServiceResult:
    """The requester takes a ``resolved`` ticket back to ``triaged`` before it closes by itself.

    Refused with ``DomainError`` when the ticket is not the caller's (reported as not found),
    is not ``resolved``, or its closing deadline has come. ``reopen_count`` goes up by one and
    the ``reopened`` event carries the reason. No limit on the number of reopens (SRS has none).
    """
    tickets.check_text(reason, "lý do", tickets.MAX_REASON_CHARS)
    ticket = _own_ticket(session, ctx, number)
    action = Action(type=ActionType.REOPEN_TICKET, ticket_id=ticket.id)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        return _deny(session, ctx, clock, action, decision, ticket)
    if ticket.status != TicketStatus.RESOLVED.value:
        raise DomainError("ticket_not_resolved", "Chỉ mở lại được ticket đã giải quyết.")
    if clock.now() >= auto_close_deadline(_resolved_at(ticket)):
        raise DomainError(
            "reopen_window_closed",
            f"Đã quá {AUTO_CLOSE_WORKING_DAYS} ngày làm việc kể từ khi ticket được giải quyết, "
            "không mở lại được. Vui lòng tạo yêu cầu mới.",
        )
    tickets.change_status(
        session, ctx, ticket, TicketStatus.TRIAGED, clock=clock, reopen_reason=reason.strip()
    )
    catalog.restore_after_reopen(session, ctx, ticket, policy=policy, clock=clock)
    audit.record(
        session,
        clock,
        ctx,
        action=action.type.value,
        target_type="ticket",
        target_id=ticket.id,
        outcome=AuditOutcome.SUCCESS,
        decision=decision,
        details={"ticket_number": ticket.number, "reopen_count": ticket.reopen_count},
        ticket_id=ticket.id,
    )
    return ServiceResult(
        decision, {**tickets.ticket_data(ticket), "reopen_count": ticket.reopen_count}
    )


def can_cancel(ticket: Ticket) -> bool:
    return TicketStatus(ticket.status) in CANCELLABLE_BY_REQUESTER


def _lock_own_ticket_after_approval(session: Session, ctx: ActionContext, number: str) -> Ticket:
    """Like ``_own_ticket``, but the approval of the ticket is locked first (lock order of
    ``approvals.decide``). The status read afterwards is the one a decision left behind."""
    ticket_id = session.scalars(select(Ticket.id).where(Ticket.number == number)).first()
    if ticket_id is not None:
        approvals.lock_request_of_ticket(session, ticket_id)
    ticket = _own_ticket(session, ctx, number)
    session.refresh(ticket)
    return ticket


def _open_catalog_request_id(session: Session, ticket: Ticket) -> int | None:
    """The catalogue request still waiting behind the ticket. A delivered one whose ticket was
    reopened is history: only the ticket is cancelled then."""
    return session.scalars(
        select(CatalogRequest.id).where(
            CatalogRequest.ticket_id == ticket.id,
            CatalogRequest.status.in_(
                [
                    CatalogRequestStatus.PENDING_APPROVAL.value,
                    CatalogRequestStatus.QUEUED.value,
                ]
            ),
        )
    ).first()


def _withdraw_access_request(
    session: Session, ctx: ActionContext, ticket: Ticket, clock: Clock
) -> None:
    approval_id = approvals.pending_request_id(session, ticket.id)
    if approval_id is None or not approvals.withdraw(session, ctx, approval_id, clock=clock):
        raise DomainError(
            "approval_already_decided", "Yêu cầu đã được người duyệt xử lý nên không thể hủy."
        )


def _announce_withdrawn(session: Session, clock: Clock, ticket: Ticket) -> None:
    """``approvals.withdraw`` moves the ticket silently; the conversation still has to learn it."""
    if ticket.conversation_id is None:
        return
    events.publish(
        session,
        clock,
        ticket.conversation_id,
        ConversationEventKind.TICKET_STATUS_CHANGED,
        {
            "ticket_number": ticket.number,
            "from_status": TicketStatus.PENDING_APPROVAL.value,
            "to_status": ticket.status,
        },
    )


def cancel_ticket(
    session: Session,
    ctx: ActionContext,
    number: str,
    *,
    policy: PolicyEngine,
    clock: Clock,
) -> ServiceResult:
    """The requester cancels their own ticket while it is ``new``, ``triaged`` or
    ``pending_approval``; what hangs on it (catalogue request, pending approval) ends with it.

    Refused with ``DomainError`` when the ticket is not the caller's (reported as not found) or
    is in any other state.
    """
    ticket = _lock_own_ticket_after_approval(session, ctx, number)
    action = Action(type=ActionType.CANCEL_OWN_TICKET, ticket_id=ticket.id)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        return _deny(session, ctx, clock, action, decision, ticket)
    if not can_cancel(ticket):
        raise DomainError("ticket_not_cancellable", CANCEL_REFUSALS[TicketStatus(ticket.status)])
    was_waiting_for_approval = ticket.status == TicketStatus.PENDING_APPROVAL.value
    request_id = _open_catalog_request_id(session, ticket)
    if request_id is not None:
        cancelled = catalog.cancel_request(session, ctx, request_id, policy=policy, clock=clock)
        if not cancelled.ok:
            return cancelled
    elif was_waiting_for_approval:
        _withdraw_access_request(session, ctx, ticket, clock)
    else:
        tickets.change_status(
            session, ctx, ticket, TicketStatus.CANCELLED, clock=clock, note=CANCEL_NOTE
        )
    session.refresh(ticket)
    if was_waiting_for_approval:
        _announce_withdrawn(session, clock, ticket)
    audit.record(
        session,
        clock,
        ctx,
        action=action.type.value,
        target_type="ticket",
        target_id=ticket.id,
        outcome=AuditOutcome.SUCCESS,
        decision=decision,
        details={"ticket_number": ticket.number},
        ticket_id=ticket.id,
    )
    return ServiceResult(decision, tickets.ticket_data(ticket))
