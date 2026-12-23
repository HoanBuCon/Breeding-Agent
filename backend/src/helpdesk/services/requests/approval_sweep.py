"""The sweep of waiting approvals (FR-APR-04): expires the overdue ones and gives those whose
approver left to another one. Runs on the ``system`` channel, one savepoint per request.
"""

import logging
from collections.abc import Callable
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.errors import ForbiddenError
from helpdesk.models.enums import (
    ApprovalStatus,
    EmploymentStatus,
    TicketEventType,
)
from helpdesk.models.itsm import ApprovalRequest, Ticket
from helpdesk.models.org import Employee
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.requests import approvals
from helpdesk.services.requests.actions import action_for
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView
from helpdesk.services.tickets import history

logger = logging.getLogger(__name__)


REASSIGNED_NOTE = (
    "Người duyệt trước không còn làm việc nên yêu cầu đã được chuyển sang người duyệt khác."
)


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
    audit.succeed(
        session,
        clock,
        ctx,
        action_type,
        decision,
        audit.AuditTarget("approval", approval.id, approval.ticket_id),
        details={"approval_number": approval.number, "approver_id": approval.approver_id},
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
    history.add_event(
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
    approval = approvals.lock_approval(session, approval_id)
    if approval is None or approval.status != ApprovalStatus.PENDING.value:
        return None
    if approvals.expire_if_outdated(session, ctx, approval, clock):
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
        return approvals.deny(session, clock, ctx, action, decision, None)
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
