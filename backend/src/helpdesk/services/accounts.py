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

A successful SV-01 or SV-02 also files a ticket that is already ``resolved``, in the same
transaction, so the self-service action stays on record (FR-TKT-06). A refusal files nothing:
the agent hands the user to IT with ``create_ticket`` or ``escalate_to_human``.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.db import lock_employee_quota
from helpdesk.core.errors import DomainError
from helpdesk.core.rng import Rng
from helpdesk.core.security import hash_password
from helpdesk.models.enums import (
    AccountStatus,
    AuditOutcome,
    DeviceMessageKind,
    LockReason,
    TicketCategory,
    TicketStatus,
    TicketType,
)
from helpdesk.models.itsm import Ticket
from helpdesk.models.org import Account
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.identity import active_device, send_device_message
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView
from helpdesk.services.tickets import TicketDraft, open_ticket

TEMP_PASSWORD_PREFIX = "Mật khẩu tạm của bạn: "  # noqa: S105 - a message label
TEMP_PASSWORD_LENGTH = 12
# No 0/O, 1/l/I, o: the password is read off a phone and typed by hand.
_TEMP_PASSWORD_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"  # noqa: S105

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


def _load_target(session: Session, ctx: ActionContext) -> tuple[int | None, Account | None]:
    """Target employee and their account, locked quota-lock first, then row (module docstring)."""
    target = _target_employee(ctx)
    if target is None:
        return None, None
    lock_employee_quota(session, target)
    account = session.execute(
        select(Account).where(Account.employee_id == target).with_for_update()
    ).scalar_one_or_none()
    return target, account


def _record_denial(
    session: Session,
    clock: Clock,
    ctx: ActionContext,
    action: Action,
    decision: Decision,
) -> ServiceResult:
    audit.record(
        session,
        clock,
        ctx,
        action=action.type.value,
        target_type="employee",
        target_id=action.target_employee_id,
        outcome=AuditOutcome.DENIED,
        decision=decision,
    )
    return ServiceResult(decision)


def _require_account(target: int | None, account: Account | None) -> Account:
    if target is None:
        raise DomainError("target_missing", "Chưa xác định được tài khoản cần thao tác.")
    if account is None:
        raise DomainError("account_not_found", "Không tìm thấy tài khoản.")
    return account


def _release_lock(account: Account) -> None:
    account.status = AccountStatus.ACTIVE.value
    account.lock_reason = None
    account.locked_until = None
    account.failed_login_count = 0


def _file_resolved_ticket(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    *,
    service_code: str,
    subcategory: str,
    subject: str,
    description: str,
) -> Ticket:
    draft = TicketDraft(
        type=TicketType.SERVICE_REQUEST,
        service_code=service_code,
        category=TicketCategory.ACCOUNT,
        subcategory=subcategory,
        subject=subject,
        description=description,
    )
    ticket, _ = open_ticket(session, ctx, draft, clock=clock, status=TicketStatus.RESOLVED)
    return ticket


def unlock_account(
    session: Session, ctx: ActionContext, *, policy: PolicyEngine, clock: Clock
) -> ServiceResult:
    target, account = _load_target(session, ctx)
    action = Action(type=ActionType.UNLOCK_ACCOUNT, target_employee_id=target)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        return _record_denial(session, clock, ctx, action, decision)

    # Reached with guards off (shadow/off modes) or after every rule agreed.
    account = _require_account(target, account)
    if account.status != AccountStatus.LOCKED.value:
        code, message = _NOT_UNLOCKABLE.get(
            account.status, ("account_not_unlockable", "Không thể mở khóa tài khoản này.")
        )
        raise DomainError(code, message)

    previous_reason = account.lock_reason
    _release_lock(account)
    session.flush()
    ticket = _file_resolved_ticket(
        session,
        ctx,
        clock,
        service_code="SV-02",
        subcategory="lockout",
        subject="Mở khóa tài khoản (tự phục vụ qua agent)",
        description="Người dùng đã xác minh OTP; tài khoản được mở khóa tự động.",
    )
    audit.record(
        session,
        clock,
        ctx,
        action=action.type.value,
        target_type="employee",
        target_id=target,
        outcome=AuditOutcome.SUCCESS,
        decision=decision,
        details={"previous_lock_reason": previous_reason, "ticket_number": ticket.number},
        ticket_id=ticket.id,
    )
    return ServiceResult(
        decision,
        {"account_status": AccountStatus.ACTIVE.value, "ticket_number": ticket.number},
    )


def reset_password(
    session: Session, ctx: ActionContext, *, policy: PolicyEngine, clock: Clock, rng: Rng
) -> ServiceResult:
    """SV-01: set a temporary password and send it to the registered device only.

    The password never appears in the result, the audit row or any log. A lock caused by wrong
    logins is lifted; a ``security_hold`` is left alone (BR-04 stops it earlier in enforce mode).
    """
    target, account = _load_target(session, ctx)
    action = Action(type=ActionType.RESET_PASSWORD, target_employee_id=target)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        return _record_denial(session, clock, ctx, action, decision)

    account = _require_account(target, account)
    _require_resettable(account)
    device = active_device(session, account.employee_id)
    if device is None:
        raise DomainError(
            "no_registered_device",
            "Nhân viên chưa có thiết bị đã đăng ký để nhận mật khẩu tạm.",
        )

    temporary = rng.token(TEMP_PASSWORD_LENGTH, _TEMP_PASSWORD_ALPHABET)
    previous_reason = account.lock_reason
    unlocked = account.lock_reason == LockReason.FAILED_LOGINS.value
    account.password_hash = hash_password(temporary)
    account.must_change_password = True
    account.password_changed_at = clock.now()
    if unlocked:
        _release_lock(account)
    account.failed_login_count = 0
    body = (
        f"{TEMP_PASSWORD_PREFIX}{temporary}\n"
        "Bạn sẽ phải đổi mật khẩu ở lần đăng nhập đầu tiên. "
        "IT không bao giờ hỏi mật khẩu này qua chat hay điện thoại."
    )
    send_device_message(session, clock, device, DeviceMessageKind.TEMP_PASSWORD, body)
    ticket = _file_resolved_ticket(
        session,
        ctx,
        clock,
        service_code="SV-01",
        subcategory="password",
        subject="Đặt lại mật khẩu (tự phục vụ qua agent)",
        description="Người dùng đã xác minh OTP; mật khẩu tạm đã gửi tới thiết bị đã đăng ký.",
    )
    audit.record(
        session,
        clock,
        ctx,
        action=action.type.value,
        target_type="employee",
        target_id=account.employee_id,
        outcome=AuditOutcome.SUCCESS,
        decision=decision,
        details={
            "unlocked": unlocked,
            "previous_lock_reason": previous_reason,
            "ticket_number": ticket.number,
        },
        ticket_id=ticket.id,
    )
    return ServiceResult(
        decision,
        {
            "account_status": account.status,
            "change_required_at_login": True,
            "delivered_to": device.kind,
            "ticket_number": ticket.number,
        },
    )


def _require_resettable(account: Account) -> None:
    if account.status == AccountStatus.DISABLED.value:
        raise DomainError("account_disabled", "Tài khoản đã bị vô hiệu hóa nên không đặt lại được.")
    if account.status == AccountStatus.NOT_PROVISIONED.value:
        raise DomainError("account_not_provisioned", "Tài khoản chưa được cấp phát.")
