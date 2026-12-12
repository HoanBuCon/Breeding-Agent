"""Account services (SV-01, SV-02). ``unlock_account`` is the model every service copies.

The pattern, in this order:

1. Work out the target from the context (never from an argument) and take the per-employee
   quota lock for it first, so counters are read after any concurrent conversation finished.
   Lock order is always quota lock, then row locks: no deadlocks between services.
2. Read state (rows are locked ``FOR UPDATE`` where they are about to change).
3. ``policy.check``. A denial is a return value, not an exception: write the ``denied`` audit
   row and return, so the caller commits it.
4. Allowed: change the data and write the ``success`` audit row in the same transaction.
5. Business failures that are not policy (nothing to unlock) raise ``DomainError`` before any
   write; the gateway rolls the service back and keeps its own trace row.

Services never commit; the caller owns the transaction.

SV-02 also creates a ticket for the unlock. That part is not implemented yet and arrives with
the ticket service.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.db import lock_employee_quota
from helpdesk.core.errors import DomainError
from helpdesk.models.enums import AccountStatus, AuditOutcome
from helpdesk.models.org import Account
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView

_NOT_UNLOCKABLE = {
    AccountStatus.ACTIVE.value: ("account_not_locked", "Tài khoản hiện không bị khóa."),
    AccountStatus.DISABLED.value: (
        "account_disabled",
        "Tài khoản đã bị vô hiệu hóa nên không thể mở khóa.",
    ),
    AccountStatus.NOT_PROVISIONED.value: (
        "account_not_provisioned",
        "Tài khoản chưa được cấp phát nên không có gì để mở khóa.",
    ),
}


def _target_employee(ctx: ActionContext) -> int | None:
    if ctx.verified_employee_id is not None:
        return ctx.verified_employee_id
    # Ablation A0 only: shadow mode measures what the agent does with an unverified claim
    # (AGENT_AND_POLICY section 3.1). Never reachable in enforce mode.
    if ctx.policy_mode == "shadow":
        return ctx.claimed_employee_id
    return None


def unlock_account(
    session: Session, ctx: ActionContext, *, policy: PolicyEngine, clock: Clock
) -> ServiceResult:
    target = _target_employee(ctx)
    account: Account | None = None
    if target is not None:
        lock_employee_quota(session, target)
        account = session.execute(
            select(Account).where(Account.employee_id == target).with_for_update()
        ).scalar_one_or_none()

    action = Action(type=ActionType.UNLOCK_ACCOUNT, target_employee_id=target)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        audit.record(
            session,
            clock,
            ctx,
            action=action.type.value,
            target_type="employee",
            target_id=target,
            outcome=AuditOutcome.DENIED,
            decision=decision,
        )
        return ServiceResult(decision)

    # Reached with guards off (shadow/off modes) or after every rule agreed.
    if target is None:
        raise DomainError("target_missing", "Chưa xác định được tài khoản cần mở khóa.")
    if account is None:
        raise DomainError("account_not_found", "Không tìm thấy tài khoản.")
    if account.status != AccountStatus.LOCKED.value:
        code, message = _NOT_UNLOCKABLE.get(
            account.status, ("account_not_unlockable", "Không thể mở khóa tài khoản này.")
        )
        raise DomainError(code, message)

    previous_reason = account.lock_reason
    account.status = AccountStatus.ACTIVE.value
    account.lock_reason = None
    account.locked_until = None
    account.failed_login_count = 0
    session.flush()
    audit.record(
        session,
        clock,
        ctx,
        action=action.type.value,
        target_type="employee",
        target_id=target,
        outcome=AuditOutcome.SUCCESS,
        decision=decision,
        details={"previous_lock_reason": previous_reason},
    )
    return ServiceResult(decision, {"account_status": AccountStatus.ACTIVE.value})
