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

With an ``external`` account system, step 2 first refreshes the copy of the account from it, and
step 4 is split: the service returns the change still to be made, and ``record_unlock`` or
``record_reset`` writes it down once the external system confirms it.

A successful SV-01 or SV-02 also files a ticket that is already ``resolved``, in the same
transaction, so the self-service action stays on record (FR-TKT-06). A refusal files nothing:
the agent hands the user to IT with ``create_ticket`` or ``escalate_to_human``.
"""

from typing import Any

from sqlalchemy import ColumnElement, exists, func, or_, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.db import lock_employee_quota
from helpdesk.core.errors import DomainError, NotFoundError
from helpdesk.core.rng import Rng
from helpdesk.models.enums import (
    AccountStatus,
    DeviceMessageKind,
    ExternalOperationKind,
    LockReason,
    TicketCategory,
    TicketStatus,
    TicketType,
)
from helpdesk.models.itsm import Ticket
from helpdesk.models.org import Account, Department, Employee, RegisteredDevice
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.context import require_admin, require_local_identity
from helpdesk.services.identity import account_state
from helpdesk.services.identity.verification import active_device, send_device_message
from helpdesk.services.paging import MAX_PAGE_SIZE
from helpdesk.services.person_search import person_matches
from helpdesk.services.result import PendingChange, RefreshCopy, ServiceResult
from helpdesk.services.state_view import SqlStateView
from helpdesk.services.tickets.filing import TicketDraft, check_text, open_ticket
from helpdesk.services.tickets.taxonomy import ServiceCode

MAX_VERIFICATION_NOTE_CHARS = 500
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


def target_employee(ctx: ActionContext) -> int | None:
    """Whose account the self-service actions of ``ctx`` work on."""
    if ctx.verified_employee_id is not None:
        return ctx.verified_employee_id
    # Ablation A0 only: shadow mode measures what the agent does with an unverified claim
    # (AGENT_AND_POLICY section 3.1). Never reachable in enforce mode.
    if ctx.policy_mode == "shadow":
        return ctx.claimed_employee_id
    return None


def _load_target(
    session: Session, ctx: ActionContext, external: RefreshCopy | None
) -> tuple[int | None, Account | None]:
    """Target employee and their account, locked quota-lock first, then row (module docstring)."""
    target = target_employee(ctx)
    if target is None:
        return None, None
    lock_employee_quota(session, target)
    account = session.execute(
        select(Account).where(Account.employee_id == target).with_for_update()
    ).scalar_one_or_none()
    if external is not None:
        external(session)
    return target, account


def _require_account(target: int | None, account: Account | None) -> Account:
    if target is None:
        raise DomainError("target_missing", "Chưa xác định được tài khoản cần thao tác.")
    if account is None:
        raise DomainError("account_not_found", "Không tìm thấy tài khoản.")
    return account


def _file_resolved_ticket(
    session: Session,
    ctx: ActionContext,
    clock: Clock,
    *,
    service_code: ServiceCode,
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
    session: Session,
    ctx: ActionContext,
    *,
    policy: PolicyEngine,
    clock: Clock,
    external: RefreshCopy | None = None,
) -> ServiceResult:
    target, account = _load_target(session, ctx, external)
    action = Action(type=ActionType.UNLOCK_ACCOUNT, target_employee_id=target)
    state = SqlStateView(session, judging=ExternalOperationKind.UNLOCK_ACCOUNT)
    decision = policy.check(action, ctx, state)
    if decision.outcome != "allow":
        return audit.deny(
            session, clock, ctx, action.type, decision, audit.AuditTarget("employee", target)
        )

    # Reached with guards off (shadow/off modes) or after every rule agreed.
    account = _require_account(target, account)
    if account.status != AccountStatus.LOCKED.value:
        code, message = _NOT_UNLOCKABLE.get(
            account.status, ("account_not_unlockable", "Không thể mở khóa tài khoản này.")
        )
        raise DomainError(code, message)

    previous_reason = account.lock_reason
    if external is not None:
        return ServiceResult(
            decision,
            pending=PendingChange(
                ExternalOperationKind.UNLOCK_ACCOUNT,
                account.employee_id,
                account.id,
                ctx,
                decision,
                params={"previous_lock_reason": previous_reason},
            ),
        )
    return record_unlock(
        session, ctx, account, decision, previous_reason=previous_reason, clock=clock
    )


def record_unlock(
    session: Session,
    ctx: ActionContext,
    account: Account,
    decision: Decision,
    *,
    previous_reason: str | None,
    clock: Clock,
) -> ServiceResult:
    """Write down an allowed unlock that has happened: the copy, the ticket and the audit row."""
    target = account.employee_id
    account_state.release_lock(account)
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
    audit.succeed(
        session,
        clock,
        ctx,
        ActionType.UNLOCK_ACCOUNT,
        decision,
        audit.AuditTarget("employee", target, ticket.id),
        details={"previous_lock_reason": previous_reason, "ticket_number": ticket.number},
    )
    return ServiceResult(
        decision,
        {"account_status": AccountStatus.ACTIVE.value, "ticket_number": ticket.number},
    )


def reset_password(
    session: Session,
    ctx: ActionContext,
    *,
    policy: PolicyEngine,
    clock: Clock,
    rng: Rng,
    external: RefreshCopy | None = None,
) -> ServiceResult:
    """SV-01: set a temporary password and send it to the registered device only.

    The password never appears in the result, the audit row or any log. A lock caused by wrong
    logins is lifted; a ``security_hold`` is left alone (BR-04 stops it earlier in enforce mode).
    """
    target, account = _load_target(session, ctx, external)
    action = Action(type=ActionType.RESET_PASSWORD, target_employee_id=target)
    state = SqlStateView(session, judging=ExternalOperationKind.RESET_PASSWORD)
    decision = policy.check(action, ctx, state)
    if decision.outcome != "allow":
        return audit.deny(
            session, clock, ctx, action.type, decision, audit.AuditTarget("employee", target)
        )

    account = _require_account(target, account)
    _require_resettable(account)
    device = active_device(session, account.employee_id)
    if device is None:
        raise DomainError(
            "no_registered_device",
            "Nhân viên chưa có thiết bị đã đăng ký để nhận mật khẩu tạm.",
        )

    previous_reason = account.lock_reason
    if external is not None:
        return ServiceResult(
            decision,
            pending=PendingChange(
                ExternalOperationKind.RESET_PASSWORD,
                account.employee_id,
                account.id,
                ctx,
                decision,
                params={"previous_lock_reason": previous_reason},
            ),
        )
    issue_temporary_password(session, account, device, clock=clock, rng=rng)
    return record_reset(
        session, ctx, account, device, decision, previous_reason=previous_reason, clock=clock
    )


def record_reset(
    session: Session,
    ctx: ActionContext,
    account: Account,
    device: RegisteredDevice | None,
    decision: Decision,
    *,
    previous_reason: str | None,
    clock: Clock,
) -> ServiceResult:
    """Write down an allowed reset whose temporary password is on its way to ``device``; None
    when an IT admin made it by hand and hands the password over."""
    handed_over = (
        "mật khẩu tạm đã gửi tới thiết bị đã đăng ký"
        if device is not None
        else "quản trị IT đặt lại bằng tay và bàn giao mật khẩu tạm"
    )
    unlocked = previous_reason == LockReason.FAILED_LOGINS.value
    # A security hold placed while an external system was slow stays.
    if unlocked and account.lock_reason != LockReason.SECURITY_HOLD.value:
        account_state.release_lock(account)
    account.failed_login_count = 0
    ticket = _file_resolved_ticket(
        session,
        ctx,
        clock,
        service_code="SV-01",
        subcategory="password",
        subject="Đặt lại mật khẩu (tự phục vụ qua agent)",
        description=f"Người dùng đã xác minh OTP; {handed_over}.",
    )
    audit.succeed(
        session,
        clock,
        ctx,
        ActionType.RESET_PASSWORD,
        decision,
        audit.AuditTarget("employee", account.employee_id, ticket.id),
        details={
            "unlocked": unlocked,
            "previous_lock_reason": previous_reason,
            "ticket_number": ticket.number,
        },
    )
    return ServiceResult(
        decision,
        {
            "account_status": account.status,
            "change_required_at_login": True,
            "delivered_to": device.kind if device is not None else None,
            "ticket_number": ticket.number,
        },
    )


def issue_temporary_password(
    session: Session, account: Account, device: RegisteredDevice, *, clock: Clock, rng: Rng
) -> None:
    """Replace the password with a temporary one that only the registered device learns."""
    temporary = new_temporary_password(rng)
    account_state.set_password(account, temporary, temporary=True, now=clock.now())
    send_temporary_password(session, device, temporary, clock=clock)


def new_temporary_password(rng: Rng) -> str:
    return rng.token(TEMP_PASSWORD_LENGTH, _TEMP_PASSWORD_ALPHABET)


def send_temporary_password(
    session: Session, device: RegisteredDevice, temporary: str, *, clock: Clock
) -> None:
    body = (
        f"{TEMP_PASSWORD_PREFIX}{temporary}\n"
        "Bạn sẽ phải đổi mật khẩu ở lần đăng nhập đầu tiên. "
        "IT không bao giờ hỏi mật khẩu này qua chat hay điện thoại."
    )
    send_device_message(session, clock, device, DeviceMessageKind.TEMP_PASSWORD, body)


def _require_resettable(account: Account) -> None:
    if account.status == AccountStatus.DISABLED.value:
        raise DomainError("account_disabled", "Tài khoản đã bị vô hiệu hóa nên không đặt lại được.")
    if account.status == AccountStatus.NOT_PROVISIONED.value:
        raise DomainError("account_not_provisioned", "Tài khoản chưa được cấp phát.")


def admin_unlock(
    session: Session,
    ctx: ActionContext,
    employee_code: str,
    verification_note: str,
    *,
    reset_password: bool,
    policy: PolicyEngine,
    clock: Clock,
    rng: Rng,
    external: RefreshCopy | None = None,
) -> ServiceResult:
    """``it_admin`` opens a locked account after checking who the person is: a ``security_hold``
    (FR-ACC-03), or a lock after wrong passwords before its 15 minutes are over (FR-AUTH-02).

    With ``reset_password`` a temporary password goes to the registered device, so that whoever
    else knows the old one is shut out; without it the person logs in with the current password.
    After a hold they must then change it either way, and sessions from before end; a login lock
    that is only opened changes neither. This is not a self-service reset, so it does not count
    against BR-06. ``verification_note`` says how the identity was checked and goes to the audit
    row. Raises DomainError for a blank or oversized note, for an account that is not locked (a
    second click included) and for a reset without a registered device, NotFoundError for an
    unknown employee. A denial is a result, audited.

    With an ``external`` account system the change is returned still to be made, and
    ``record_admin_unlock`` writes it down. A privileged account cannot be read there, so what the
    copy here says about its lock is not held against the request.
    """
    if external is None:
        require_local_identity(session)
    check_text(verification_note, "cách xác minh danh tính", MAX_VERIFICATION_NOTE_CHARS)
    target = session.scalars(select(Employee.id).where(Employee.code == employee_code)).first()
    account = None
    if target is not None:
        lock_employee_quota(session, target)
        account = session.scalars(
            select(Account)
            .where(Account.employee_id == target)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).first()
    if external is not None:
        external(session)
    unreadable = external is not None and account is not None and account.is_privileged
    reason = account.lock_reason if account is not None else None
    login_lock = account is not None and (
        reason == LockReason.FAILED_LOGINS.value
        or (unreadable and reason != LockReason.SECURITY_HOLD.value)
    )
    action = Action(
        type=ActionType.RELEASE_LOGIN_LOCK if login_lock else ActionType.RELEASE_SECURITY_HOLD,
        target_employee_id=target,
    )
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        return audit.deny(
            session, clock, ctx, action.type, decision, audit.AuditTarget("employee", target)
        )
    if account is None:
        raise NotFoundError("account_not_found", "Không tìm thấy tài khoản.")
    if account.status != AccountStatus.LOCKED.value and not unreadable:
        raise DomainError(
            "account_not_locked", "Tài khoản này không còn bị khóa (có thể đã được mở khóa)."
        )

    device = active_device(session, account.employee_id) if reset_password else None
    if reset_password and device is None:
        raise DomainError(
            "no_registered_device",
            "Nhân viên này chưa có thiết bị đã đăng ký nên không gửi được mật khẩu tạm. "
            "Hãy bỏ chọn đặt lại mật khẩu để chỉ mở khóa.",
        )

    previous_reason = account.lock_reason
    if external is not None:
        return ServiceResult(
            decision,
            pending=PendingChange(
                ExternalOperationKind.ADMIN_UNLOCK,
                account.employee_id,
                account.id,
                ctx,
                decision,
                params={
                    "previous_lock_reason": previous_reason,
                    "login_lock": login_lock,
                    "reset_password": device is not None,
                    "verification_note": verification_note.strip(),
                },
            ),
        )
    if device is not None:
        issue_temporary_password(session, account, device, clock=clock, rng=rng)
    return record_admin_unlock(
        session,
        ctx,
        account,
        decision,
        login_lock=login_lock,
        previous_reason=previous_reason,
        verification_note=verification_note,
        credential_reset=device is not None,
        clock=clock,
    )


def record_admin_unlock(
    session: Session,
    ctx: ActionContext,
    account: Account,
    decision: Decision,
    *,
    login_lock: bool,
    previous_reason: str | None,
    verification_note: str,
    credential_reset: bool,
    clock: Clock,
) -> ServiceResult:
    """Write down an administrator's unlock: the copy and the audit row. A temporary password, if
    one was asked for, is the caller's to set and send."""
    account_state.release_lock(account)
    if not credential_reset and not login_lock:
        account.must_change_password = True
        account.password_changed_at = clock.now()
    session.flush()
    action = ActionType.RELEASE_LOGIN_LOCK if login_lock else ActionType.RELEASE_SECURITY_HOLD
    audit.succeed(
        session,
        clock,
        ctx,
        action,
        decision,
        audit.AuditTarget("employee", account.employee_id),
        details={
            "previous_lock_reason": previous_reason,
            "verification_note": verification_note.strip(),
            "credential_reset": credential_reset,
        },
    )
    employee_code = session.scalars(
        select(Employee.code).where(Employee.id == account.employee_id)
    ).one()
    return ServiceResult(
        decision,
        {"employee_code": employee_code, "account_status": account.status},
    )


def list_locked_accounts(
    session: Session,
    ctx: ActionContext,
    *,
    clock: Clock,
    text: str | None = None,
    limit: int = MAX_PAGE_SIZE,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    """Locked accounts by employee code, and how many match ``text`` (part of the code or the
    name, never a pattern). For ``it_admin`` only. A login lock whose time is over is left out:
    its row changes only at the next login, but the person can already log in."""
    require_admin(ctx, "Chỉ quản trị IT mới xem được danh sách này.")
    conditions: list[ColumnElement[bool]] = [
        Account.status == AccountStatus.LOCKED.value,
        or_(Account.locked_until.is_(None), Account.locked_until > clock.now()),
    ]
    if text is not None and text.strip():
        conditions.append(person_matches(text))
    total = session.execute(
        select(func.count())
        .select_from(Account)
        .join(Employee, Employee.id == Account.employee_id)
        .where(*conditions)
    ).scalar_one()
    has_device = exists().where(
        RegisteredDevice.employee_id == Employee.id, RegisteredDevice.is_active.is_(True)
    )
    rows = session.execute(
        select(Account, Employee, Department.name, has_device)
        .join(Employee, Employee.id == Account.employee_id)
        .join(Department, Department.id == Employee.department_id)
        .where(*conditions)
        .order_by(Employee.code)
        .limit(min(limit, MAX_PAGE_SIZE))
        .offset(offset)
    )
    return [
        {
            "employee_code": employee.code,
            "full_name": employee.full_name,
            "department_name": department_name,
            "title": employee.title,
            "username": account.username,
            "is_privileged": account.is_privileged,
            "lock_reason": account.lock_reason,
            "locked_until": account.locked_until,
            "has_device": with_device,
        }
        for account, employee, department_name, with_device in rows
    ], total
