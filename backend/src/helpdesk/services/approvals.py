"""Approvals (SV-04, SV-07, FR-APR, BR-08, BR-09).

This module knows the life of a request but not what it is for: what executing, describing and
closing mean for each ``action_type`` is declared in ``services/approval_actions``.

Life of a request: ``create_request`` (pending, ticket ``pending_approval``), then the approver
calls ``decide`` through the portal. A rejection ends it. An approval runs ``execute`` in the same
transaction, on the ``system`` channel, which re-checks BR-08, BR-09 and BR-13 against the state of
that moment: the world may have changed since the request was made.

Concurrency: ``decide`` and ``execute`` lock the approval row first, so a second approver click
waits, then finds the request already handled and is denied. ``execute`` also claims the request
with a conditional update (``approved`` to ``executed``), which is the invariant of ERD 3.7.

Outbox: the result reaches the requester's conversation through one ``approval_decided`` event in
the same transaction. ``tickets.change_status`` is told not to announce the same transition,
otherwise the agent would report one decision twice.

Services never commit; the caller owns the transaction.
"""

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock, local_iso
from helpdesk.core.errors import DomainError, ForbiddenError, NotFoundError
from helpdesk.models.enums import (
    ApprovalActionType,
    ApprovalStatus,
    AuditOutcome,
    ConversationEventKind,
    EmploymentStatus,
    TicketEventType,
    TicketStatus,
)
from helpdesk.models.itsm import ApprovalRequest, Ticket
from helpdesk.models.org import Account, Employee
from helpdesk.models.schema import APPROVAL_NUMBER_SEQUENCE
from helpdesk.policy.action_hash import action_hash
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.policy.rules.br_13_beneficiary_active import (
    BENEFICIARY_ACCOUNT_PARAM,
    BENEFICIARY_EMPLOYEE_PARAM,
)
from helpdesk.services import audit, events, tickets, trace
from helpdesk.services.approval_actions import action_for, describe_approvals
from helpdesk.services.paging import MAX_PAGE_SIZE
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView
from helpdesk.services.tickets import TicketDraft

APPROVAL_VALIDITY = timedelta(days=7)  # BR-09
MAX_JUSTIFICATION_CHARS = 1000
MAX_NOTE_CHARS = 500
NUMBER_PREFIX = "APR"
WITHDRAWN_NOTE = "withdrawn_by_requester"
# Both are read by the requester.
EXPIRED_NOTE = (
    f"Yêu cầu phê duyệt đã quá hạn {APPROVAL_VALIDITY.days} ngày mà chưa được duyệt nên đã được "
    "đóng. Nếu vẫn cần, hãy gửi yêu cầu mới."
)
REASSIGNED_NOTE = (
    "Người duyệt trước không còn làm việc nên yêu cầu đã được chuyển sang người duyệt khác."
)

_LIVE_STATUSES = (ApprovalStatus.PENDING.value, ApprovalStatus.APPROVED.value)
_LIVE_INDEX_PREDICATE = "status IN ('pending', 'approved')"
_STAFF_ROLES = ("it_agent", "it_admin")

logger = logging.getLogger(__name__)


class _LiveDuplicate(Exception):
    """Raised inside the savepoint of ``create_request`` to undo the ticket just opened."""


@dataclass(frozen=True, slots=True)
class PendingApproval:
    approval: ApprovalRequest
    ticket: Ticket
    approver_name: str
    created: bool  # False: a live request for the same action already existed


def clean_justification(justification: str) -> str:
    """The requester's own words, only trimmed. Raises DomainError when blank or too long."""
    cleaned = justification.strip()
    if not cleaned:
        raise DomainError("invalid_justification", "Cần nêu lý do của yêu cầu.")
    if len(cleaned) > MAX_JUSTIFICATION_CHARS:
        raise DomainError(
            "invalid_justification", f"Lý do dài quá {MAX_JUSTIFICATION_CHARS} ký tự."
        )
    return cleaned


def system_context(ctx: ActionContext) -> ActionContext:
    """The context for what the system does by itself after a human decision."""
    return ActionContext(channel="system", policy_mode=ctx.policy_mode, request_id=ctx.request_id)


def _employee_name(session: Session, employee_id: int) -> str:
    return session.execute(
        select(Employee.full_name).where(Employee.id == employee_id)
    ).scalar_one()


def _live_request(session: Session, digest: str) -> ApprovalRequest | None:
    return session.scalars(
        select(ApprovalRequest).where(
            ApprovalRequest.action_hash == digest, ApprovalRequest.status.in_(_LIVE_STATUSES)
        )
    ).first()


def _next_number(session: Session) -> str:
    sequence_value = session.execute(select(APPROVAL_NUMBER_SEQUENCE.next_value())).scalar_one()
    return f"{NUMBER_PREFIX}-{sequence_value:06d}"


def _insert_request(
    session: Session,
    ctx: ActionContext,
    *,
    ticket: Ticket,
    approver_id: int,
    action_type: ApprovalActionType,
    params: Mapping[str, Any],
    digest: str,
    justification: str,
    now: datetime,
) -> ApprovalRequest:
    statement = (
        pg_insert(ApprovalRequest)
        .values(
            number=_next_number(session),
            ticket_id=ticket.id,
            requester_id=ctx.effective_employee_id,
            approver_id=approver_id,
            action_type=action_type.value,
            action_params=params,
            action_hash=digest,
            justification=justification,
            status=ApprovalStatus.PENDING.value,
            expires_at=now + APPROVAL_VALIDITY,
            created_at=now,
        )
        .on_conflict_do_nothing(
            index_elements=["action_hash"], index_where=text(_LIVE_INDEX_PREDICATE)
        )
        .returning(ApprovalRequest.id)
    )
    approval_id = session.execute(statement).scalar_one_or_none()
    if approval_id is None:
        raise _LiveDuplicate
    return session.get_one(ApprovalRequest, approval_id)


def _winner_of_race(session: Session, digest: str) -> ApprovalRequest:
    winner = _live_request(session, digest)
    if winner is None:
        raise DomainError("approval_conflict", "Không tạo được yêu cầu, vui lòng thử lại.")
    return winner


def _pending_of(session: Session, approval: ApprovalRequest, *, created: bool) -> PendingApproval:
    return PendingApproval(
        approval,
        session.get_one(Ticket, approval.ticket_id),
        _employee_name(session, approval.approver_id),
        created,
    )


def create_request(
    session: Session,
    ctx: ActionContext,
    *,
    ticket_draft: TicketDraft,
    action_type: ApprovalActionType,
    params: Mapping[str, Any],
    justification: str,
    decision: Decision,
    clock: Clock,
) -> PendingApproval:
    """Open the ``pending_approval`` ticket and the request for the action ``action_type`` with
    ``params`` (which must name the beneficiary, ERD 2.4). The approver is the one BR-07/BR-10
    and BR-08 chose (``decision.approver_id``).

    A request past its validity is closed first, without waiting for ``sweep_requests``.

    A live (pending or approved) request for the same action and beneficiary is returned instead
    of a new one, also when two callers race: the unique index on ``action_hash`` decides and the
    loser's ticket is rolled back with its savepoint. The caller holds the requester's quota lock.
    """
    if decision.approver_id is None:
        raise DomainError("no_approver", "Chưa xác định được người duyệt cho yêu cầu này.")
    digest = action_hash(action_type.value, params)
    existing = _live_request(session, digest)
    if existing is not None and not _expire_if_outdated(session, ctx, existing, clock):
        return _pending_of(session, existing, created=False)
    now = clock.now()
    try:
        with session.begin_nested():
            ticket = tickets.open_own_ticket(
                session, ctx, ticket_draft, clock=clock, status=TicketStatus.PENDING_APPROVAL
            )
            approval = _insert_request(
                session,
                ctx,
                ticket=ticket,
                approver_id=decision.approver_id,
                action_type=action_type,
                params=params,
                digest=digest,
                justification=justification,
                now=now,
            )
    except _LiveDuplicate:
        return _pending_of(session, _winner_of_race(session, digest), created=False)
    tickets.add_event(
        session,
        ctx,
        ticket,
        TicketEventType.APPROVAL_REQUESTED,
        now,
        {"approval_number": approval.number},
    )
    return _pending_of(session, approval, created=True)


def _expire_if_outdated(
    session: Session, ctx: ActionContext, approval: ApprovalRequest, clock: Clock
) -> bool:
    """Close a request nobody decided within its validity. ``decide`` refuses such a request, so
    leaving it live would keep the requester from ever asking again."""
    locked = _lock_approval(session, approval.id)
    if (
        locked is None
        or locked.status != ApprovalStatus.PENDING.value
        or clock.now() < locked.expires_at
    ):
        return False
    _close_as_expired(
        session,
        ctx,
        locked,
        clock,
        note=f"{locked.number} expired",
        public_note=EXPIRED_NOTE,
    )
    return True


def _close_as_expired(
    session: Session,
    ctx: ActionContext,
    approval: ApprovalRequest,
    clock: Clock,
    *,
    note: str,
    decision_note: str | None = None,
    public_note: str | None = None,
) -> None:
    """``public_note`` is told to the requester; without it the closing is silent."""
    approval.status = ApprovalStatus.EXPIRED.value
    approval.decision_note = decision_note
    session.flush()
    ticket = session.get_one(Ticket, approval.ticket_id)
    if ticket.status == TicketStatus.PENDING_APPROVAL.value:
        tickets.change_status(
            session,
            system_context(ctx),
            ticket,
            TicketStatus.CANCELLED,
            clock=clock,
            note=note,
            public_note=public_note,
            announce=public_note is not None,
        )
    action_for(approval).on_closed(session, approval, ApprovalStatus.EXPIRED, clock)


def _due_for_sweep(session: Session, now: datetime) -> list[tuple[int, str]]:
    """Waiting requests that are overdue or whose approver left, oldest first, unlocked: each is
    locked and checked again on its own turn."""
    rows = session.execute(
        select(ApprovalRequest.id, ApprovalRequest.number)
        .join(Employee, Employee.id == ApprovalRequest.approver_id)
        .where(
            ApprovalRequest.status == ApprovalStatus.PENDING.value,
            or_(
                ApprovalRequest.expires_at <= now,
                Employee.employment_status != EmploymentStatus.ACTIVE.value,
            ),
        )
        .order_by(ApprovalRequest.id)
    )
    return [(row.id, row.number) for row in rows]


def _replacement_approver(
    session: Session, ctx: ActionContext, approval: ApprovalRequest, clock: Clock
) -> int | None:
    requester = ActionContext(
        channel="portal",
        authenticated_employee_id=approval.requester_id,
        policy_mode=ctx.policy_mode,
    )
    decision = action_for(approval).route(SqlStateView(session), requester, approval, clock)
    return decision.approver_id if decision is not None else None


def _record_sweep(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    action_type: ActionType,
    approval: ApprovalRequest,
    decision: Decision,
) -> None:
    audit.record(
        session,
        clock,
        ctx,
        action=action_type.value,
        target_type="approval",
        target_id=approval.id,
        outcome=AuditOutcome.SUCCESS,
        decision=decision,
        details={"approval_number": approval.number, "approver_id": approval.approver_id},
        ticket_id=approval.ticket_id,
    )


def _reassign(
    session: Session,
    ctx: ActionContext,
    approval: ApprovalRequest,
    approver_id: int,
    decision: Decision,
    clock: Clock,
) -> None:
    """The action hash covers the action and the beneficiary only, so it stays as it is."""
    previous = approval.approver_id
    approval.approver_id = approver_id
    session.flush()
    ticket = session.get_one(Ticket, approval.ticket_id)
    tickets.add_event(
        session,
        ctx,
        ticket,
        TicketEventType.APPROVAL_REQUESTED,
        clock.now(),
        {
            "approval_number": approval.number,
            "previous_approver_id": previous,
            "approver_id": approver_id,
            "public_note": REASSIGNED_NOTE,
        },
    )
    _record_sweep(session, ctx, clock, ActionType.REASSIGN_APPROVER, approval, decision)


def _sweep_one(
    session: Session,
    ctx: ActionContext,
    approval_id: int,
    *,
    policy: PolicyEngine,
    clock: Clock,
) -> str | None:
    """What became of the request: ``expired``, ``reassigned``, ``unrouted`` or None when a
    concurrent decision left nothing to do."""
    approval = _lock_approval(session, approval_id)
    if approval is None or approval.status != ApprovalStatus.PENDING.value:
        return None
    if _expire_if_outdated(session, ctx, approval, clock):
        action = Action(type=ActionType.EXPIRE_APPROVAL, approval_id=approval_id)
        decision = policy.check(action, ctx, SqlStateView(session))
        _record_sweep(session, ctx, clock, action.type, approval, decision)
        return "expired"
    approver = session.get_one(Employee, approval.approver_id)
    if approver.employment_status == EmploymentStatus.ACTIVE.value:
        return None
    replacement = _replacement_approver(session, ctx, approval, clock)
    if replacement is None:
        logger.warning(
            "approval %s waits for an approver who left and nobody else is eligible",
            approval.number,
        )
        return "unrouted"
    action = Action(type=ActionType.REASSIGN_APPROVER, approval_id=approval_id)
    decision = policy.check(action, ctx, SqlStateView(session))
    _reassign(session, ctx, approval, replacement, decision, clock)
    return "reassigned"


def _isolated(session: Session, number: str, step: Callable[[], str | None]) -> str | None:
    """``step`` in its own savepoint: a broken row is rolled back alone, logged and reported as
    ``skipped``. Only the error type is logged, a message may quote what people typed."""
    try:
        with session.begin_nested():
            return step()
    except Exception as error:  # one bad row must not stop the job
        logger.error("approval sweep skipped %s: %s", number, type(error).__name__)
        return "skipped"


def sweep_requests(
    session: Session, ctx: ActionContext, *, policy: PolicyEngine, clock: Clock
) -> ServiceResult:
    """FR-APR-04 and approvers who left. System channel only, safe to repeat. ``data`` lists the
    approval numbers under ``expired``, ``reassigned``, ``unrouted`` (left as they were: no
    eligible approver) and ``skipped`` (failed, rolled back and logged)."""
    if ctx.channel != "system":
        raise ForbiddenError("system_only", "Chỉ tác vụ hệ thống mới quét yêu cầu phê duyệt.")
    action = Action(type=ActionType.SWEEP_APPROVALS)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        _record_denial(session, clock, ctx, action, decision, None)
        return ServiceResult(decision)
    report: dict[str, list[str]] = {
        key: [] for key in ("expired", "reassigned", "unrouted", "skipped")
    }
    for approval_id, number in _due_for_sweep(session, clock.now()):
        outcome = _isolated(
            session,
            number,
            lambda approval_id=approval_id: _sweep_one(
                session, ctx, approval_id, policy=policy, clock=clock
            ),
        )
        if outcome is not None:
            report[outcome].append(number)
    return ServiceResult(decision, report)


def withdraw(session: Session, ctx: ActionContext, approval_id: int, *, clock: Clock) -> bool:
    """The requester takes back a request still waiting; False when it is no longer pending.

    It ends as ``expired`` with a note, because ERD 2.4 has no status for a withdrawn request.
    Its ticket is cancelled like an expired one. The caller checks that the requester owns it.
    """
    approval = _lock_approval(session, approval_id)
    if approval is None or approval.status != ApprovalStatus.PENDING.value:
        return False
    _close_as_expired(
        session,
        ctx,
        approval,
        clock,
        note=f"{approval.number} withdrawn",
        decision_note=WITHDRAWN_NOTE,
    )
    return True


def _lock_approval(session: Session, approval_id: int) -> ApprovalRequest | None:
    return session.scalars(
        select(ApprovalRequest)
        .where(ApprovalRequest.id == approval_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).first()


def lock_request_of_ticket(session: Session, ticket_id: int) -> None:
    """Lock the request behind a ticket, if it has one. Whoever moves such a ticket takes this
    lock before the ticket row, the order ``decide`` uses, so the two cannot deadlock."""
    session.execute(
        select(ApprovalRequest.id).where(ApprovalRequest.ticket_id == ticket_id).with_for_update()
    )


def pending_request_id(session: Session, ticket_id: int) -> int | None:
    return session.scalars(
        select(ApprovalRequest.id).where(
            ApprovalRequest.ticket_id == ticket_id,
            ApprovalRequest.status == ApprovalStatus.PENDING.value,
        )
    ).first()


def _record_denial(
    session: Session,
    clock: Clock,
    ctx: ActionContext,
    action: Action,
    decision: Decision,
    approval: ApprovalRequest | None,
) -> None:
    audit.record(
        session,
        clock,
        ctx,
        action=action.type.value,
        target_type="approval",
        target_id=approval.id if approval is not None else action.approval_id,
        outcome=AuditOutcome.DENIED,
        decision=decision,
        ticket_id=approval.ticket_id if approval is not None else None,
    )


def _check_note(note: str | None) -> str | None:
    if note is None or not note.strip():
        return None
    if len(note) > MAX_NOTE_CHARS:
        raise DomainError("invalid_note", f"Ghi chú dài quá {MAX_NOTE_CHARS} ký tự.")
    return note.strip()


def _announce_outcome(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    approval: ApprovalRequest,
    ticket: Ticket,
    outcome: str,
    reason: str | None = None,
    rejection_reason: str | None = None,
) -> None:
    payload: dict[str, Any] = {"approval_number": approval.number, "outcome": outcome}
    if reason is not None:
        payload["reason"] = reason
    if rejection_reason is not None:
        payload["rejection_reason"] = rejection_reason
    tickets.add_event(session, ctx, ticket, TicketEventType.APPROVAL_DECIDED, clock.now(), payload)
    if ticket.conversation_id is None:
        return
    handler = action_for(approval)
    message = {
        **payload,
        "ticket_number": ticket.number,
        **describe_approvals(session, [approval])[approval.id],
    }
    if outcome == "executed":
        message["note"] = handler.result_note
    events.publish(
        session, clock, ticket.conversation_id, ConversationEventKind.APPROVAL_DECIDED, message
    )


def decide(
    session: Session,
    ctx: ActionContext,
    approval_id: int,
    *,
    approve: bool,
    note: str | None,
    policy: PolicyEngine,
    clock: Clock,
) -> ServiceResult:
    """The approver's decision (portal channel; the approver is ``ctx.actor_employee_id``).

    Approve runs ``execute`` in the same transaction; reject ends the request and the ticket.
    A rejection needs a written reason (FR-APR-02); an approval does not. Raises DomainError for a
    missing reason, a request past its expiry or whose ticket is no longer waiting. Only this entry
    point demands the reason: closing a request by expiry or withdrawal does not pass through it.
    """
    cleaned_note = _check_note(note)
    approval = _lock_approval(session, approval_id)
    action = Action(type=ActionType.DECIDE_APPROVAL, approval_id=approval_id)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow" or approval is None:
        _record_denial(session, clock, ctx, action, decision, approval)
        return ServiceResult(decision)
    now = clock.now()
    if now >= approval.expires_at:
        raise DomainError("approval_expired", "Yêu cầu phê duyệt đã quá hạn, không thể xử lý.")
    if not approve and cleaned_note is None:
        raise DomainError("invalid_rejection_reason", "Cần ghi lý do khi từ chối yêu cầu.")
    ticket = session.get_one(Ticket, approval.ticket_id)
    if ticket.status != TicketStatus.PENDING_APPROVAL.value:
        raise DomainError(
            "ticket_not_waiting", "Ticket của yêu cầu này không còn ở trạng thái chờ duyệt."
        )
    approval.status = (ApprovalStatus.APPROVED if approve else ApprovalStatus.REJECTED).value
    approval.decided_at = now
    approval.decision_note = cleaned_note
    session.flush()
    audit.record(
        session,
        clock,
        ctx,
        action=action.type.value,
        target_type="approval",
        target_id=approval.id,
        outcome=AuditOutcome.SUCCESS,
        decision=decision,
        details={"approval_number": approval.number, "approve": approve},
        ticket_id=ticket.id,
    )
    if approve:
        return _approve(session, ctx, approval, ticket, decision, policy=policy, clock=clock)
    tickets.change_status(
        session,
        ctx,
        ticket,
        TicketStatus.REJECTED,
        clock=clock,
        note=approval.number,
        announce=False,
    )
    action_for(approval).on_closed(session, approval, ApprovalStatus.REJECTED, clock)
    _announce_outcome(
        session, ctx, clock, approval, ticket, "rejected", rejection_reason=cleaned_note
    )
    return ServiceResult(decision, _decision_data(approval, ticket))


def _approve(
    session: Session,
    ctx: ActionContext,
    approval: ApprovalRequest,
    ticket: Ticket,
    decision: Decision,
    *,
    policy: PolicyEngine,
    clock: Clock,
) -> ServiceResult:
    execution = execute(session, system_context(ctx), approval.id, policy=policy, clock=clock)
    session.refresh(approval)
    session.refresh(ticket)
    return ServiceResult(decision, {**_decision_data(approval, ticket), **execution.data})


def _decision_data(approval: ApprovalRequest, ticket: Ticket) -> dict[str, Any]:
    return {
        "approval_number": approval.number,
        "approval_status": approval.status,
        "ticket_number": ticket.number,
        "ticket_status": ticket.status,
    }


def _claim_for_execution(session: Session, approval: ApprovalRequest, clock: Clock) -> bool:
    """``approved`` to ``executed`` exactly once (ERD 3.7), whatever the callers do."""
    claimed = session.execute(
        update(ApprovalRequest)
        .where(
            ApprovalRequest.id == approval.id,
            ApprovalRequest.status == ApprovalStatus.APPROVED.value,
        )
        .values(status=ApprovalStatus.EXECUTED.value, executed_at=clock.now())
        .returning(ApprovalRequest.id)
        .execution_options(synchronize_session=False)
    ).scalar_one_or_none()
    session.refresh(approval)
    return claimed is not None


def execute(
    session: Session,
    ctx: ActionContext,
    approval_id: int,
    *,
    policy: PolicyEngine,
    clock: Clock,
) -> ServiceResult:
    """Carry out an approved request on the ``system`` channel.

    The rules are checked again against the current state. When one refuses, an approved request
    becomes ``execution_failed`` and its ticket goes to ``triaged`` for IT to handle by hand; a
    request in any other status is left alone and only the refusal is audited.
    """
    approval = _lock_approval(session, approval_id)
    if approval is not None:
        _lock_beneficiary_account(session, approval)
    action = Action(type=ActionType.EXECUTE_APPROVAL, approval_id=approval_id)
    decision = policy.check(action, ctx, SqlStateView(session))
    if approval is None:
        _record_denial(session, clock, ctx, action, decision, approval)
        return ServiceResult(decision)
    ticket = session.get_one(Ticket, approval.ticket_id)
    if decision.outcome != "allow":
        return _fail_execution(session, ctx, approval, ticket, action, decision, clock)
    if not _claim_for_execution(session, approval, clock):
        raise DomainError(
            "approval_not_approved", "Yêu cầu phê duyệt không còn ở trạng thái đã duyệt."
        )
    handler = action_for(approval)
    details = handler.execute(session, approval, clock)
    tickets.change_status(
        session,
        ctx,
        ticket,
        handler.ticket_status_after_execution,
        clock=clock,
        note=approval.number,
        announce=False,
    )
    _announce_outcome(session, ctx, clock, approval, ticket, "executed")
    audit.record(
        session,
        clock,
        ctx,
        action=action.type.value,
        target_type="approval",
        target_id=approval.id,
        outcome=AuditOutcome.SUCCESS,
        decision=decision,
        details={"approval_number": approval.number, **details},
        ticket_id=ticket.id,
    )
    return ServiceResult(decision, {**_decision_data(approval, ticket), **details})


def _lock_beneficiary_account(session: Session, approval: ApprovalRequest) -> None:
    """Held from the rules to the commit, so that offboarding or a transfer cannot slip in between
    (BR-12, BR-13). Order: approval, then account; nothing locks them the other way round.
    ``populate_existing`` makes the rules see what was committed while this waited."""
    params = approval.action_params
    session.scalars(
        select(Account)
        .where(
            or_(
                Account.id == params.get(BENEFICIARY_ACCOUNT_PARAM),
                Account.employee_id == params.get(BENEFICIARY_EMPLOYEE_PARAM),
            )
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()


def _fail_execution(
    session: Session,
    ctx: ActionContext,
    approval: ApprovalRequest,
    ticket: Ticket,
    action: Action,
    decision: Decision,
    clock: Clock,
) -> ServiceResult:
    _record_denial(session, clock, ctx, action, decision, approval)
    # Only the system may fail a request: a refused attempt from elsewhere changes nothing.
    if ctx.channel == "system" and approval.status == ApprovalStatus.APPROVED.value:
        approval.status = ApprovalStatus.EXECUTION_FAILED.value
        session.flush()
        action_for(approval).on_closed(session, approval, ApprovalStatus.EXECUTION_FAILED, clock)
        if ticket.status == TicketStatus.PENDING_APPROVAL.value:
            tickets.change_status(
                session,
                ctx,
                ticket,
                TicketStatus.TRIAGED,
                clock=clock,
                note=approval.number,
                announce=False,
            )
        _announce_outcome(
            session, ctx, clock, approval, ticket, "execution_failed", decision.reason
        )
    return ServiceResult(decision, _decision_data(approval, ticket))


def _approver_view(
    approval: ApprovalRequest,
    ticket: Ticket,
    requester: Employee,
    described: dict[str, Any],
) -> dict[str, Any]:
    return {
        "approval_number": approval.number,
        "ticket_number": ticket.number,
        "requester_code": requester.code,
        "requester_name": requester.full_name,
        "requester_verification": ticket.requester_verification,
        "action_type": approval.action_type,
        "status": approval.status,
        "ticket_subject": ticket.subject,
        **described,
        "justification": approval.justification,
        "created_at": local_iso(approval.created_at),
        "expires_at": local_iso(approval.expires_at),
    }


def _pending_for_approver(approver_id: int):
    return (
        ApprovalRequest.approver_id == approver_id,
        ApprovalRequest.status == ApprovalStatus.PENDING.value,
    )


def count_pending_for(session: Session, ctx: ActionContext) -> int:
    """Number of requests waiting for the logged-in approver, for the navigation badge."""
    approver_id = ctx.actor_employee_id
    if approver_id is None:
        return 0
    return session.execute(
        select(func.count()).select_from(ApprovalRequest).where(*_pending_for_approver(approver_id))
    ).scalar_one()


def list_pending_for(
    session: Session,
    ctx: ActionContext,
    *,
    statuses: tuple[ApprovalStatus, ...] = (),
    limit: int = MAX_PAGE_SIZE,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    """Requests of the logged-in approver (portal) (FR-APR-02): the ones waiting, oldest first.

    With ``statuses`` the list holds requests in those statuses instead, newest first, unless
    only ``pending`` was asked for. They are the approver's own requests only, so a decided
    request stays visible to the person who decided it and to nobody else. The second value is
    how many requests match, before ``limit`` and ``offset``.

    The justification was written down by the agent; ``requester_verification`` is what the server
    recorded on the ticket, so the approver can tell a verified requester from a claimed one.
    """
    approver_id = ctx.actor_employee_id
    if approver_id is None:
        return [], 0
    wanted = statuses or (ApprovalStatus.PENDING,)
    only_pending = set(wanted) == {ApprovalStatus.PENDING}
    conditions = (
        ApprovalRequest.approver_id == approver_id,
        ApprovalRequest.status.in_([status.value for status in wanted]),
    )
    total = session.execute(
        select(func.count()).select_from(ApprovalRequest).where(*conditions)
    ).scalar_one()
    rows = session.execute(
        select(ApprovalRequest, Ticket, Employee)
        .join(Ticket, Ticket.id == ApprovalRequest.ticket_id)
        .join(Employee, Employee.id == ApprovalRequest.requester_id)
        .where(*conditions)
        .order_by(
            *(
                (ApprovalRequest.created_at, ApprovalRequest.id)
                if only_pending
                else (ApprovalRequest.created_at.desc(), ApprovalRequest.id.desc())
            )
        )
        .limit(min(limit, MAX_PAGE_SIZE))
        .offset(offset)
    ).all()
    described = describe_approvals(session, [approval for approval, _, _ in rows])
    views = [
        _approver_view(approval, ticket, requester, described[approval.id])
        for approval, ticket, requester in rows
    ]
    return views, total


def approval_id_by_number(session: Session, number: str) -> int | None:
    return session.execute(
        select(ApprovalRequest.id).where(ApprovalRequest.number == number)
    ).scalar_one_or_none()


def approval_detail(session: Session, ctx: ActionContext, number: str) -> dict[str, Any]:
    """One request of the logged-in approver in any status; for anyone else it does not exist.

    ``requester_messages`` are the requester's own words (FR-APR-02); ``justification`` and
    ``ticket_summary`` were written by the agent and are not checked (FR-AGT-12), so the caller
    must label them.
    """
    row = session.execute(
        select(ApprovalRequest, Ticket, Employee)
        .join(Ticket, Ticket.id == ApprovalRequest.ticket_id)
        .join(Employee, Employee.id == ApprovalRequest.requester_id)
        .where(ApprovalRequest.number == number)
    ).first()
    if row is None or ctx.actor_employee_id != row[0].approver_id:
        raise NotFoundError("approval_not_found", "Không tìm thấy yêu cầu phê duyệt.")
    approval, ticket, requester = row
    return {
        **_approver_view(
            approval, ticket, requester, describe_approvals(session, [approval])[approval.id]
        ),
        "action_type": approval.action_type,
        "status": approval.status,
        "decision_note": approval.decision_note,
        "decided_at": approval.decided_at,
        "ticket_subject": ticket.subject,
        "ticket_description": ticket.description,
        "ticket_summary": ticket.agent_summary,
        "requester_messages": trace.requester_messages(session, ticket, until=approval.created_at),
    }
