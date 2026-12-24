"""Portal login and password change (FR-AUTH-01, 02, 05). Services never commit.

Both go through ``PolicyEngine.check`` and audit in the caller's transaction like every other
service, but no rule limits them today: a wrong password is answered here, with the counter and
the lock of FR-AUTH-02. A refusal is a return value so that the audit row of a failed login is
committed with the caller. The audit rows never hold a password or the typed user name (people
paste passwords into the user-name box).

Which accounts exist is not revealed: an unknown user name, a wrong password and an account
without a password all answer ``invalid_credentials``, and the password hash is checked in every
case. ``locked`` and ``disabled`` are only reported to someone who knew the password.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cache
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.db import lock_source_quota
from helpdesk.core.errors import InvalidInputError, UnauthenticatedError
from helpdesk.core.security import hash_password, verify_password
from helpdesk.models.audit import AuditLog
from helpdesk.models.enums import AccountStatus, AuditOutcome, EmploymentStatus, LockReason
from helpdesk.models.org import Account, Employee
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.context import require_local_identity
from helpdesk.services.identity import account_state
from helpdesk.services.state_view import SqlStateView

MAX_FAILED_LOGINS = 5  # FR-AUTH-02
LOGIN_LOCK_DURATION = timedelta(minutes=15)  # FR-AUTH-02
LOGIN_FAILURES_PER_NETWORK = 20
LOGIN_FAILURE_WINDOW = timedelta(minutes=15)
MIN_PASSWORD_LENGTH = 12  # published policy CS-001
MAX_PASSWORD_LENGTH = 128

LoginStatus = Literal["ok", "invalid_credentials", "locked", "disabled", "denied", "throttled"]
PasswordChangeStatus = Literal["ok", "wrong_current_password", "locked", "denied"]

_ACCOUNT_TARGET = "account"
THROTTLED_REASON = "too_many_attempts"
# Audit reasons of a login that guessed wrong; the refusals that follow a throttle do not count,
# otherwise a blocked network could never get out.
_FAILED_GUESS_REASONS = ("unknown_account", "wrong_password", "locked_by_failures")
_DUMMY_PASSWORD = "not-a-real-password"  # noqa: S105 - input of the dummy hash below


@dataclass(frozen=True, slots=True)
class LoginResult:
    status: LoginStatus
    employee_id: int | None = None
    must_change_password: bool = False
    password_stamp: int = 0
    locked_until: datetime | None = None
    decision: Decision | None = None


@dataclass(frozen=True, slots=True)
class PasswordChangeResult:
    status: PasswordChangeStatus
    password_stamp: int = 0
    locked_until: datetime | None = None
    decision: Decision | None = None


@dataclass(frozen=True, slots=True)
class SessionAccount:
    employee: Employee
    account: Account


@cache
def _dummy_hash() -> str:
    return hash_password(_DUMMY_PASSWORD)


def password_stamp(account: Account) -> int:
    """Changes whenever the password does, so a session cookie dies with the password it was
    issued for (a reset by the agent included)."""
    changed = account.password_changed_at
    return int(changed.timestamp()) if changed is not None else 0


def _find(session: Session, *conditions) -> tuple[Account, Employee] | None:
    row = session.execute(
        select(Account, Employee)
        .join(Employee, Employee.id == Account.employee_id)
        .where(*conditions)
        .with_for_update(of=Account)
    ).first()
    return (row[0], row[1]) if row is not None else None


def _release_expired_lock(account: Account, now: datetime) -> None:
    """FR-AUTH-02: a lock caused by wrong passwords ends by itself after its time."""
    if (
        account.status == AccountStatus.LOCKED.value
        and account.lock_reason == LockReason.FAILED_LOGINS.value
        and account.locked_until is not None
        and account.locked_until <= now
    ):
        account_state.release_lock(account)


def _record(
    session: Session,
    clock: Clock,
    ctx: ActionContext,
    action: Action,
    outcome: AuditOutcome,
    *,
    decision: Decision,
    reason: str,
) -> None:
    audit.record(
        session,
        clock,
        ctx,
        action=action.type.value,
        target_type=_ACCOUNT_TARGET,
        target_id=action.target_employee_id,
        outcome=outcome,
        decision=decision,
        details={"result": reason, "network": ctx.source_key},
    )


def _register_wrong_password(account: Account, now: datetime) -> bool:
    """Count one wrong password; True when it locked the account."""
    account.failed_login_count += 1
    if account.failed_login_count < MAX_FAILED_LOGINS:
        return False
    account.status = AccountStatus.LOCKED.value
    account.lock_reason = LockReason.FAILED_LOGINS.value
    account.locked_until = now + LOGIN_LOCK_DURATION
    return True


def _judge(
    account: Account | None, employee: Employee | None, password_is_right: bool, now: datetime
) -> tuple[LoginStatus, str]:
    """Status and audit reason of one attempt. Counts the failure on an active account."""
    if account is None or employee is None:
        return "invalid_credentials", "unknown_account"
    if not password_is_right:
        if account.status == AccountStatus.ACTIVE.value and _register_wrong_password(account, now):
            return "locked", "locked_by_failures"
        return "invalid_credentials", "wrong_password"
    if (
        account.status == AccountStatus.DISABLED.value
        or employee.employment_status != EmploymentStatus.ACTIVE.value
    ):
        return "disabled", "account_disabled"
    if account.status == AccountStatus.LOCKED.value:
        return "locked", "account_locked"
    if account.status != AccountStatus.ACTIVE.value:
        return "invalid_credentials", "account_not_provisioned"
    return "ok", "ok"


def _network_is_throttled(session: Session, ctx: ActionContext, clock: Clock) -> bool:
    """Too many wrong guesses from this network lately. ``ctx.source_key`` is the keyed hash of
    the network (never the address). Counted from the audit log; the lock keeps parallel
    attempts from all passing at 19."""
    if not ctx.source_key:
        return False
    lock_source_quota(session, f"login:{ctx.source_key}")
    failures = session.execute(
        select(func.count())
        .select_from(AuditLog)
        .where(
            AuditLog.action == ActionType.LOGIN.value,
            AuditLog.outcome == AuditOutcome.DENIED.value,
            AuditLog.details["network"].astext == ctx.source_key,
            AuditLog.details["result"].astext.in_(_FAILED_GUESS_REASONS),
            AuditLog.ts > clock.now() - LOGIN_FAILURE_WINDOW,
        )
    ).scalar_one()
    return failures >= LOGIN_FAILURES_PER_NETWORK


def _attempt(
    session: Session,
    ctx: ActionContext,
    found: tuple[Account, Employee] | None,
    password_is_right: Callable[[Account | None], bool],
    *,
    policy: PolicyEngine,
    clock: Clock,
) -> LoginResult:
    action = Action(type=ActionType.LOGIN, target_employee_id=found[1].id if found else None)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        _record(session, clock, ctx, action, AuditOutcome.DENIED, decision=decision, reason="rule")
        return LoginResult("denied", decision=decision)
    if _network_is_throttled(session, ctx, clock):
        _record(
            session,
            clock,
            ctx,
            action,
            AuditOutcome.DENIED,
            decision=decision,
            reason=THROTTLED_REASON,
        )
        return LoginResult("throttled", decision=decision)
    account, employee = found if found is not None else (None, None)
    now = clock.now()
    if account is not None:
        _release_expired_lock(account, now)
    status, reason = _judge(account, employee, password_is_right(account), now)
    if account is None or employee is None or status != "ok":
        _record(session, clock, ctx, action, AuditOutcome.DENIED, decision=decision, reason=reason)
        locked_until = account.locked_until if account is not None and status == "locked" else None
        return LoginResult(status, locked_until=locked_until, decision=decision)
    account.failed_login_count = 0
    session.flush()
    signed_in = ctx.model_copy(
        update={"actor_employee_id": employee.id, "authenticated_employee_id": employee.id}
    )
    _record(
        session, clock, signed_in, action, AuditOutcome.SUCCESS, decision=decision, reason=reason
    )
    return LoginResult(
        "ok",
        employee_id=employee.id,
        must_change_password=account.must_change_password,
        password_stamp=password_stamp(account),
        decision=decision,
    )


def login(
    session: Session,
    ctx: ActionContext,
    *,
    username: str,
    password: str,
    policy: PolicyEngine,
    clock: Clock,
) -> LoginResult:
    """User name and password. ``ctx`` is the anonymous portal context of the request."""
    require_local_identity(session)
    found = _find(session, Account.username == username.strip().lower())

    def password_is_right(account: Account | None) -> bool:
        stored = account.password_hash if account is not None else None
        return verify_password(stored or _dummy_hash(), password) and stored is not None

    return _attempt(session, ctx, found, password_is_right, policy=policy, clock=clock)


def login_as_demo(
    session: Session,
    ctx: ActionContext,
    *,
    employee_code: str,
    policy: PolicyEngine,
    clock: Clock,
) -> LoginResult:
    """Quick login of demo mode (FR-AUTH-04): no password, but the state of the account still
    counts, so a locked or disabled persona cannot be entered. The caller checks DEMO_MODE."""
    require_local_identity(session)
    found = _find(session, Employee.code == employee_code.strip().upper())
    return _attempt(
        session, ctx, found, lambda account: account is not None, policy=policy, clock=clock
    )


def session_account(session: Session, employee_id: int, stamp: int) -> SessionAccount | None:
    """The employee and account behind a session cookie, or None when it must stop working:
    unknown or inactive employee, account not active, or password changed since the login."""
    row = session.execute(
        select(Employee, Account)
        .join(Account, Account.employee_id == Employee.id)
        .where(Employee.id == employee_id)
    ).first()
    if row is None:
        return None
    employee, account = row
    if (
        employee.employment_status != EmploymentStatus.ACTIVE.value
        or account.status != AccountStatus.ACTIVE.value
        or password_stamp(account) != stamp
    ):
        return None
    return SessionAccount(employee, account)


def _check_new_password(new_password: str, current_password: str, username: str) -> None:
    if not MIN_PASSWORD_LENGTH <= len(new_password) <= MAX_PASSWORD_LENGTH:
        raise InvalidInputError(
            "weak_password",
            f"Mật khẩu mới cần từ {MIN_PASSWORD_LENGTH} đến {MAX_PASSWORD_LENGTH} ký tự.",
        )
    if new_password == current_password:
        raise InvalidInputError("weak_password", "Mật khẩu mới phải khác mật khẩu hiện tại.")
    if username.lower() in new_password.lower():
        raise InvalidInputError("weak_password", "Mật khẩu mới không được chứa tên đăng nhập.")


def change_own_password(
    session: Session,
    ctx: ActionContext,
    *,
    current_password: str,
    new_password: str,
    policy: PolicyEngine,
    clock: Clock,
) -> PasswordChangeResult:
    """The logged-in employee sets a new password (clears ``must_change_password``).

    A wrong current password counts like a wrong login, otherwise a stolen session could guess
    the password here without limit. Raises DomainError ``weak_password`` before any write.
    """
    require_local_identity(session)
    found = _find(session, Account.employee_id == ctx.actor_employee_id)
    if found is None:
        raise UnauthenticatedError("not_authenticated", "Phiên đăng nhập không còn hiệu lực.")
    account, employee = found
    _check_new_password(new_password, current_password, account.username)
    action = Action(type=ActionType.CHANGE_OWN_PASSWORD, target_employee_id=employee.id)
    decision = policy.check(action, ctx, SqlStateView(session))
    if decision.outcome != "allow":
        _record(session, clock, ctx, action, AuditOutcome.DENIED, decision=decision, reason="rule")
        return PasswordChangeResult("denied", decision=decision)
    now = clock.now()
    if not verify_password(account.password_hash, current_password):
        locked = _register_wrong_password(account, now)
        reason = "locked_by_failures" if locked else "wrong_current_password"
        _record(session, clock, ctx, action, AuditOutcome.DENIED, decision=decision, reason=reason)
        status: PasswordChangeStatus = "locked" if locked else "wrong_current_password"
        return PasswordChangeResult(status, locked_until=account.locked_until, decision=decision)
    account_state.set_password(account, new_password, temporary=False, now=now)
    account.failed_login_count = 0
    session.flush()
    _record(session, clock, ctx, action, AuditOutcome.SUCCESS, decision=decision, reason="ok")
    return PasswordChangeResult("ok", password_stamp=password_stamp(account), decision=decision)
