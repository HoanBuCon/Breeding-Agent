"""Approvals (SV-04, FR-APR, BR-08, BR-09).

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

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock, local_iso
from helpdesk.core.errors import DomainError
from helpdesk.models.access import GroupMembership, Resource
from helpdesk.models.enums import (
    ApprovalActionType,
    ApprovalStatus,
    AuditOutcome,
    ConversationEventKind,
    GrantedVia,
    TicketEventType,
    TicketStatus,
)
from helpdesk.models.itsm import ApprovalRequest, Ticket
from helpdesk.models.org import Employee
from helpdesk.models.schema import APPROVAL_NUMBER_SEQUENCE
from helpdesk.policy.action_hash import action_hash
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit, events, tickets
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView
from helpdesk.services.tickets import TicketDraft

APPROVAL_VALIDITY = timedelta(days=7)  # BR-09
MAX_JUSTIFICATION_CHARS = 1000
MAX_NOTE_CHARS = 500
MAX_LISTED_APPROVALS = 50
NUMBER_PREFIX = "APR"

_LIVE_STATUSES = (ApprovalStatus.PENDING.value, ApprovalStatus.APPROVED.value)
_LIVE_INDEX_PREDICATE = "status IN ('pending', 'approved')"
_STAFF_ROLES = ("it_agent", "it_admin")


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
        raise DomainError("invalid_justification", "Cần nêu lý do xin quyền truy cập.")
    if len(cleaned) > MAX_JUSTIFICATION_CHARS:
        raise DomainError(
            "invalid_justification", f"Lý do dài quá {MAX_JUSTIFICATION_CHARS} ký tự."
        )
    return cleaned


def _system_context(ctx: ActionContext) -> ActionContext:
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
    params: dict[str, Any],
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
            action_type=ApprovalActionType.GRANT_ACCESS.value,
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
    beneficiary_account_id: int,
    resource_code: str,
    justification: str,
    decision: Decision,
    clock: Clock,
) -> PendingApproval:
    """Open the ``pending_approval`` ticket and the request for granting ``resource_code`` to the
    account. The approver is the one BR-07/BR-08 chose (``decision.approver_id``).

    A request past its validity is closed first (the sweep job of FR-APR-04 is P2).

    A live (pending or approved) request for the same action and beneficiary is returned instead
    of a new one, also when two callers race: the unique index on ``action_hash`` decides and the
    loser's ticket is rolled back with its savepoint. The caller holds the requester's quota lock.
    """
    if decision.approver_id is None:
        raise DomainError("no_approver", "Chưa xác định được người duyệt cho yêu cầu này.")
    params = {"beneficiary_account_id": beneficiary_account_id, "resource_code": resource_code}
    digest = action_hash(ApprovalActionType.GRANT_ACCESS.value, params)
    existing = _live_request(session, digest)
    if existing is not None and not _expire_if_outdated(session, ctx, existing, clock):
        return _pending_of(session, existing, created=False)
    now = clock.now()
    try:
        with session.begin_nested():
            ticket, _ = tickets.open_ticket(
                session, ctx, ticket_draft, clock=clock, status=TicketStatus.PENDING_APPROVAL
            )
            approval = _insert_request(
                session,
                ctx,
                ticket=ticket,
                approver_id=decision.approver_id,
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
    locked.status = ApprovalStatus.EXPIRED.value
    session.flush()
    ticket = session.get_one(Ticket, locked.ticket_id)
    if ticket.status == TicketStatus.PENDING_APPROVAL.value:
        tickets.change_status(
            session,
            _system_context(ctx),
            ticket,
            TicketStatus.CANCELLED,
            clock=clock,
            note=f"{locked.number} expired",
            announce=False,
        )
    return True


def _lock_approval(session: Session, approval_id: int) -> ApprovalRequest | None:
    return session.scalars(
        select(ApprovalRequest)
        .where(ApprovalRequest.id == approval_id)
        .with_for_update()
        .execution_options(populate_existing=True)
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


def _find_resource(session: Session, approval: ApprovalRequest) -> Resource | None:
    return session.execute(
        select(Resource).where(Resource.code == approval.action_params["resource_code"])
    ).scalar_one_or_none()


def _announce_outcome(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    approval: ApprovalRequest,
    ticket: Ticket,
    outcome: str,
    reason: str | None = None,
) -> None:
    payload: dict[str, Any] = {"approval_number": approval.number, "outcome": outcome}
    if reason is not None:
        payload["reason"] = reason
    tickets.add_event(session, ctx, ticket, TicketEventType.APPROVAL_DECIDED, clock.now(), payload)
    if ticket.conversation_id is None:
        return
    resource = _find_resource(session, approval)
    events.publish(
        session,
        clock,
        ticket.conversation_id,
        ConversationEventKind.APPROVAL_DECIDED,
        {
            **payload,
            "ticket_number": ticket.number,
            "resource_code": resource.code if resource else None,
            "resource_name": resource.name if resource else None,
        },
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
    Raises DomainError for a request past its expiry or whose ticket is no longer waiting.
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
    _announce_outcome(session, ctx, clock, approval, ticket, "rejected")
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
    execution = execute(session, _system_context(ctx), approval.id, policy=policy, clock=clock)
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


def _grant_membership(
    session: Session, approval: ApprovalRequest, resource: Resource, clock: Clock
) -> bool:
    """False when the beneficiary was already a member, for instance through another route."""
    statement = (
        pg_insert(GroupMembership)
        .values(
            group_id=resource.access_group_id,
            account_id=approval.action_params["beneficiary_account_id"],
            granted_at=clock.now(),
            granted_via=GrantedVia.APPROVAL.value,
            source_ticket_id=approval.ticket_id,
        )
        .on_conflict_do_nothing(index_elements=["group_id", "account_id"])
        .returning(GroupMembership.id)
    )
    return session.execute(statement).scalar_one_or_none() is not None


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
    resource = _find_resource(session, approval)
    if resource is None:
        raise DomainError("resource_not_found", "Tài nguyên trong yêu cầu không còn tồn tại.")
    newly_granted = _grant_membership(session, approval, resource, clock)
    tickets.change_status(
        session,
        ctx,
        ticket,
        TicketStatus.RESOLVED,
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
        details={
            "approval_number": approval.number,
            "resource_code": resource.code,
            "newly_granted": newly_granted,
        },
        ticket_id=ticket.id,
    )
    return ServiceResult(
        decision, {**_decision_data(approval, ticket), "newly_granted": newly_granted}
    )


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


def list_pending_for(session: Session, ctx: ActionContext) -> list[dict[str, Any]]:
    """Requests waiting for the logged-in approver (portal), oldest first (FR-APR-02).

    The justification is the requester's own text; ``requester_verification`` is what the server
    recorded on the ticket, so the approver can tell a verified requester from a claimed one.
    """
    approver_id = ctx.actor_employee_id
    if approver_id is None:
        return []
    rows = session.execute(
        select(ApprovalRequest, Ticket, Employee)
        .join(Ticket, Ticket.id == ApprovalRequest.ticket_id)
        .join(Employee, Employee.id == ApprovalRequest.requester_id)
        .where(
            ApprovalRequest.approver_id == approver_id,
            ApprovalRequest.status == ApprovalStatus.PENDING.value,
        )
        .order_by(ApprovalRequest.created_at, ApprovalRequest.id)
        .limit(MAX_LISTED_APPROVALS)
    ).all()
    names = _resource_names(session, [row.ApprovalRequest for row in rows])
    return [
        {
            "approval_number": approval.number,
            "ticket_number": ticket.number,
            "requester_code": requester.code,
            "requester_name": requester.full_name,
            "requester_verification": ticket.requester_verification,
            "resource_code": approval.action_params["resource_code"],
            "resource_name": names.get(approval.action_params["resource_code"]),
            "justification": approval.justification,
            "created_at": local_iso(approval.created_at),
            "expires_at": local_iso(approval.expires_at),
        }
        for approval, ticket, requester in rows
    ]


def _resource_names(session: Session, approvals: list[ApprovalRequest]) -> dict[str, str]:
    codes = {approval.action_params["resource_code"] for approval in approvals}
    if not codes:
        return {}
    rows = session.execute(select(Resource.code, Resource.name).where(Resource.code.in_(codes)))
    return {code: name for code, name in rows}
