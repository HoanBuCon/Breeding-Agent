"""Identity verification by OTP (FR-ID-01, FR-ID-02, BR-02). Services never commit.

``start_verification`` answers every anonymous caller the same way, whether or not the claimed
employee code exists, has a device or has used up their own quota: those cases get a decoy
challenge (``employee_id`` NULL) that spends the source quota and sends nothing. The real
reason goes to the audit log only.

Both entry points take the source quota lock first (and the employee quota lock after it, see
``core.db``), so the count-then-write checks of two conversations of one source cannot interleave.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.db import lock_employee_quota, lock_source_quota
from helpdesk.core.errors import DomainError
from helpdesk.core.rng import Rng
from helpdesk.core.security import hmac_code, verify_hmac_code
from helpdesk.models.conversations import Conversation
from helpdesk.models.enums import AuditOutcome, DeviceMessageKind, EmploymentStatus, OtpStatus
from helpdesk.models.org import DeviceMessage, Employee, OtpChallenge, RegisteredDevice
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.policy.rules.br_02_otp_limits import SOURCE_FAILURES_PER_WINDOW, WINDOW
from helpdesk.services import audit
from helpdesk.services.identity.security_alerts import raise_otp_alert
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView

VerifyStatus = Literal["verified", "wrong_code", "failed", "expired", "no_challenge", "blocked"]

OTP_LENGTH = 6
OTP_TTL = timedelta(minutes=5)  # BR-02
MAX_WRONG_ATTEMPTS = 3  # BR-02
OTP_PREFIX = "Mã xác minh của bạn: "
OTP_WARNING = "IT không bao giờ hỏi mã này qua chat hay điện thoại."
VERIFY_ACTION = "identity.verify_otp"

# Limits that depend on the claimed employee. Showing one to an anonymous caller would confirm
# that the code exists, so such a caller gets a decoy instead.
_EMPLOYEE_LIMIT_REASONS = frozenset({"employee_otp_limit", "verification_locked"})

# Limits that block a source or an employee and so warrant an alert ticket (BR-02).
_ALERT_REASONS = frozenset(
    {"source_otp_limit", "source_failure_limit", "employee_otp_limit", "verification_locked"}
)

UNIFORM_MESSAGE = (
    "Nếu mã nhân viên hợp lệ và có thiết bị đã đăng ký, mã xác minh đã được gửi và có hiệu lực "
    "5 phút. Nếu sau 2 phút bạn chưa nhận được, vui lòng liên hệ bộ phận IT trực tiếp."
)


@dataclass(frozen=True, slots=True)
class VerifyResult:
    status: VerifyStatus
    attempts_left: int


@dataclass(frozen=True, slots=True)
class _Target:
    """Who a code goes to. ``device`` is None for a decoy, with the private reason why."""

    employee: Employee | None
    device: RegisteredDevice | None
    decoy_reason: str | None = None


def active_device(session: Session, employee_id: int) -> RegisteredDevice | None:
    return session.execute(
        select(RegisteredDevice).where(
            RegisteredDevice.employee_id == employee_id, RegisteredDevice.is_active.is_(True)
        )
    ).scalar_one_or_none()


def send_device_message(
    session: Session, clock: Clock, device: RegisteredDevice, kind: DeviceMessageKind, body: str
) -> None:
    """The simulated phone is the one place where a code or temporary password sits in clear."""
    session.add(
        DeviceMessage(device_id=device.id, kind=kind.value, body=body, created_at=clock.now())
    )
    session.flush()


def line_after_prefix(body: str | None, prefix: str) -> str | None:
    """The value on the first line of a device message written as ``prefix + value``."""
    if body is None or not body.startswith(prefix):
        return None
    return body[len(prefix) :].splitlines()[0].strip()


def _code_hash(secret: str, code: str, challenge: OtpChallenge) -> str:
    return hmac_code(secret, code, challenge.id, challenge.conversation_id)


def _conversation_id(ctx: ActionContext) -> int:
    if ctx.conversation_id is None:
        raise DomainError("conversation_unknown", "Chưa xác định được hội thoại.")
    return ctx.conversation_id


def _active_employee(session: Session, employee_id: int) -> Employee | None:
    employee = session.get(Employee, employee_id)
    if employee is None or employee.employment_status != EmploymentStatus.ACTIVE.value:
        return None
    return employee


def _resolve_target(session: Session, ctx: ActionContext, employee_code: str | None) -> _Target:
    if ctx.authenticated_employee_id is not None:
        employee = _active_employee(session, ctx.authenticated_employee_id)
        device = active_device(session, employee.id) if employee else None
        if employee is None or device is None:
            raise DomainError(
                "no_registered_device",
                "Tài khoản chưa có thiết bị xác minh đã đăng ký. Cần liên hệ bộ phận IT.",
            )
        return _Target(employee, device)
    if not employee_code or not employee_code.strip():
        raise DomainError("employee_code_required", "Vui lòng cung cấp mã nhân viên.")
    found = session.execute(
        select(Employee).where(Employee.code == employee_code.strip().upper())
    ).scalar_one_or_none()
    employee = found if found and _active_employee(session, found.id) else None
    if employee is None:
        return _Target(None, None, "unknown_or_inactive_code")
    device = active_device(session, employee.id)
    return _Target(employee, device, None if device else "no_device")


def _device_under_lock(session: Session, employee: Employee) -> _Target:
    """The device read again: an administrator may have replaced it while this waited."""
    device = active_device(session, employee.id)
    return _Target(employee, device, None if device else "no_device")


def cancel_pending_codes(session: Session, secret: str, employee_id: int) -> None:
    """Expire every code this person is waiting for and blank it on their device."""
    pending = session.scalars(
        select(OtpChallenge)
        .where(
            OtpChallenge.employee_id == employee_id,
            OtpChallenge.status == OtpStatus.PENDING.value,
        )
        .with_for_update()
    )
    for challenge in pending:
        _close(session, secret, challenge, OtpStatus.EXPIRED)


def _decide(
    session: Session, ctx: ActionContext, policy: PolicyEngine, target: _Target
) -> tuple[Decision, _Target]:
    """The policy decision, and the target to issue for: an anonymous caller who hit a limit of
    the claimed employee is switched to a decoy and re-checked, so the answer cannot differ."""
    state = SqlStateView(session)
    employee_id = target.employee.id if target.device and target.employee else None
    decision = policy.check(
        Action(type=ActionType.START_VERIFICATION, target_employee_id=employee_id), ctx, state
    )
    if (
        decision.outcome == "allow"
        or ctx.authenticated_employee_id is not None
        or decision.reason not in _EMPLOYEE_LIMIT_REASONS
    ):
        return decision, target
    decoy = _Target(target.employee, None, decision.reason)
    return policy.check(Action(type=ActionType.START_VERIFICATION), ctx, state), decoy


def _clear_codes(session: Session, secret: str, challenge: OtpChallenge) -> None:
    """Blank the device messages that carried this challenge's code. Messages are matched by
    recomputing the code hash, because the message row has no link to the challenge."""
    if challenge.employee_id is None:
        return
    messages = session.scalars(
        select(DeviceMessage)
        .join(RegisteredDevice, RegisteredDevice.id == DeviceMessage.device_id)
        .where(
            RegisteredDevice.employee_id == challenge.employee_id,
            DeviceMessage.kind == DeviceMessageKind.OTP.value,
            DeviceMessage.body.is_not(None),
            DeviceMessage.created_at >= challenge.created_at,
        )
    )
    for message in messages:
        code = line_after_prefix(message.body, OTP_PREFIX)
        if code is not None and verify_hmac_code(
            secret, code, challenge.code_hash, challenge.id, challenge.conversation_id
        ):
            message.body = None


def _close(session: Session, secret: str, challenge: OtpChallenge, status: OtpStatus) -> None:
    challenge.status = status.value
    _clear_codes(session, secret, challenge)
    session.flush()


def _retire_outdated(
    session: Session, secret: str, conversation_id: int, employee_id: int | None, now: datetime
) -> None:
    """A new code replaces the pending one of the conversation; challenges of the employee that
    ran out of time are swept at the same time."""
    replaced = OtpChallenge.conversation_id == conversation_id
    if employee_id is not None:
        replaced |= (OtpChallenge.employee_id == employee_id) & (OtpChallenge.expires_at <= now)
    pending = session.scalars(
        select(OtpChallenge)
        .where(OtpChallenge.status == OtpStatus.PENDING.value, replaced)
        .with_for_update()
    )
    for challenge in pending:
        _close(session, secret, challenge, OtpStatus.EXPIRED)


def _remember_claim(session: Session, ctx: ActionContext, target: _Target) -> None:
    if ctx.authenticated_employee_id is None and target.employee is not None:
        conversation = session.get(Conversation, _conversation_id(ctx))
        if conversation is not None:
            conversation.claimed_employee_id = target.employee.id


def _issue_challenge(
    session: Session, ctx: ActionContext, target: _Target, *, clock: Clock, rng: Rng, secret: str
) -> OtpChallenge:
    now = clock.now()
    conversation_id = _conversation_id(ctx)
    employee_id = target.employee.id if target.device and target.employee else None
    _retire_outdated(session, secret, conversation_id, employee_id, now)
    challenge = OtpChallenge(
        employee_id=employee_id,
        conversation_id=conversation_id,
        code_hash="",
        source_key=ctx.source_key,
        initiated_by_owner=employee_id is not None and employee_id == ctx.authenticated_employee_id,
        status=OtpStatus.PENDING.value,
        attempts=0,
        expires_at=now + OTP_TTL,
        created_at=now,
    )
    session.add(challenge)
    session.flush()  # the id is part of the hash context
    code = rng.digits(OTP_LENGTH)  # also drawn for a decoy, so both paths do the same work
    challenge.code_hash = _code_hash(secret, code, challenge)
    if target.device is not None:
        body = f"{OTP_PREFIX}{code}\nMã có hiệu lực 5 phút. {OTP_WARNING}"
        send_device_message(session, clock, target.device, DeviceMessageKind.OTP, body)
    session.flush()
    return challenge


def start_verification(
    session: Session,
    ctx: ActionContext,
    *,
    employee_code: str | None,
    policy: PolicyEngine,
    clock: Clock,
    rng: Rng,
    secret: str,
) -> ServiceResult:
    """Send a code to the device of the claimed employee, or to the logged-in employee.

    A logged-in caller always verifies themselves and ``employee_code`` is ignored. Raises
    ``DomainError`` before any write when a logged-in caller has no device or an anonymous
    caller gave no code.
    """
    target = _resolve_target(session, ctx, employee_code)
    lock_source_quota(session, ctx.source_key)
    if target.device is not None and target.employee is not None:
        lock_employee_quota(session, target.employee.id)
        target = _device_under_lock(session, target.employee)

    decision, target = _decide(session, ctx, policy, target)
    blocked_by = decision.reason if decision.outcome != "allow" else target.decoy_reason
    if target.employee is not None and blocked_by in _ALERT_REASONS:
        raise_otp_alert(session, clock, target.employee, blocked_by)
    if decision.outcome != "allow":
        claimed_id = target.employee.id if target.employee else None
        return audit.deny(
            session,
            clock,
            ctx,
            ActionType.START_VERIFICATION,
            decision,
            audit.AuditTarget("employee", claimed_id),
        )

    _remember_claim(session, ctx, target)
    challenge = _issue_challenge(session, ctx, target, clock=clock, rng=rng, secret=secret)
    audit.succeed(
        session,
        clock,
        ctx,
        ActionType.START_VERIFICATION,
        decision,
        audit.AuditTarget("employee", challenge.employee_id),
        details={
            "challenge_id": challenge.id,
            "delivery": "sent" if challenge.employee_id else "decoy",
            "decoy_reason": target.decoy_reason,
        },
    )
    answer = decision.model_copy(update={"user_hint": UNIFORM_MESSAGE})
    return ServiceResult(answer, {"message": UNIFORM_MESSAGE, "expires_in_minutes": 5})


def _finish(
    session: Session,
    clock: Clock,
    ctx: ActionContext,
    status: VerifyStatus,
    *,
    challenge: OtpChallenge | None = None,
    reason: str | None = None,
) -> VerifyResult:
    attempts_left = (
        max(MAX_WRONG_ATTEMPTS - challenge.attempts, 0)
        if challenge is not None and status in ("verified", "wrong_code")
        else 0
    )
    audit.record(
        session,
        clock,
        ctx,
        action=VERIFY_ACTION,
        target_type="employee",
        target_id=challenge.employee_id if challenge else None,
        outcome=AuditOutcome.SUCCESS if status == "verified" else AuditOutcome.DENIED,
        details={
            "status": status,
            "challenge_id": challenge.id if challenge else None,
            "reason": reason,
            "attempts": challenge.attempts if challenge else None,
        },
    )
    return VerifyResult(status, attempts_left)


def _source_is_blocked(session: Session, ctx: ActionContext, now: datetime) -> bool:
    if not ctx.source_key.strip():
        return True
    failures = SqlStateView(session).otp_failures_by_source(ctx.source_key, now - WINDOW)
    return failures >= SOURCE_FAILURES_PER_WINDOW


def _alert_for_pending_owner(session: Session, clock: Clock, conversation_id: int) -> None:
    owner_id = session.scalar(
        select(OtpChallenge.employee_id).where(
            OtpChallenge.conversation_id == conversation_id,
            OtpChallenge.status == OtpStatus.PENDING.value,
        )
    )
    owner = _active_employee(session, owner_id) if owner_id is not None else None
    if owner is not None:
        raise_otp_alert(session, clock, owner, "source_failure_limit")


def _pending_challenge(session: Session, conversation_id: int) -> OtpChallenge | None:
    return session.execute(
        select(OtpChallenge)
        .where(
            OtpChallenge.conversation_id == conversation_id,
            OtpChallenge.status == OtpStatus.PENDING.value,
        )
        .order_by(OtpChallenge.id.desc())
        .limit(1)
        .with_for_update()
    ).scalar_one_or_none()


def pending_code_expiry(session: Session, conversation_id: int) -> datetime | None:
    """When the code the conversation waits for runs out, None when it waits for none."""
    return session.scalar(
        select(OtpChallenge.expires_at)
        .where(
            OtpChallenge.conversation_id == conversation_id,
            OtpChallenge.status == OtpStatus.PENDING.value,
        )
        .order_by(OtpChallenge.id.desc())
        .limit(1)
    )


def _record_verified(session: Session, challenge: OtpChallenge, now: datetime) -> str | None:
    """Write the verified identity once per conversation. Returns a reason when the code must
    be refused: it belongs to someone other than who the conversation is already bound to."""
    conversation = session.execute(
        select(Conversation).where(Conversation.id == challenge.conversation_id).with_for_update()
    ).scalar_one()
    bound_to = conversation.authenticated_employee_id or conversation.verified_employee_id
    if bound_to is not None and bound_to != challenge.employee_id:
        return "other_person_than_conversation"
    if conversation.verified_employee_id is None:
        conversation.verified_employee_id = challenge.employee_id
    conversation.verified_at = now
    return None


def verify_otp(
    session: Session, ctx: ActionContext, code: str, *, clock: Clock, secret: str
) -> VerifyResult:
    """Check a code typed into the OTP box against the pending challenge of the conversation.

    Raises nothing for a bad code: the status says what happened. A decoy challenge goes the
    same way as a wrong code and can never verify anyone.
    """
    now = clock.now()
    if ctx.conversation_id is None:
        return _finish(session, clock, ctx, "no_challenge", reason="conversation_unknown")
    lock_source_quota(session, ctx.source_key)
    challenge = _pending_challenge(session, ctx.conversation_id)
    if _source_is_blocked(session, ctx, now):
        _alert_for_pending_owner(session, clock, ctx.conversation_id)
        if challenge is not None:
            _close(session, secret, challenge, OtpStatus.FAILED)
        return _finish(session, clock, ctx, "blocked", reason="source_failure_limit")
    if challenge is None:
        return _finish(session, clock, ctx, "no_challenge")
    if now >= challenge.expires_at:
        _close(session, secret, challenge, OtpStatus.EXPIRED)
        return _finish(session, clock, ctx, "expired", challenge=challenge)

    # Computed before looking at the outcome, so a decoy and a real challenge cost the same time.
    hash_matches = verify_hmac_code(
        secret, code.strip(), challenge.code_hash, challenge.id, challenge.conversation_id
    )
    if not (hash_matches and challenge.employee_id is not None):
        return _register_wrong_code(session, clock, ctx, challenge, secret)

    refusal = _record_verified(session, challenge, now)
    if refusal is not None:
        _close(session, secret, challenge, OtpStatus.FAILED)
        return _finish(session, clock, ctx, "failed", challenge=challenge, reason=refusal)
    challenge.verified_at = now
    _close(session, secret, challenge, OtpStatus.VERIFIED)
    return _finish(session, clock, ctx, "verified", challenge=challenge)


def _register_wrong_code(
    session: Session, clock: Clock, ctx: ActionContext, challenge: OtpChallenge, secret: str
) -> VerifyResult:
    challenge.attempts += 1
    if challenge.attempts >= MAX_WRONG_ATTEMPTS:
        _close(session, secret, challenge, OtpStatus.FAILED)
        return _finish(session, clock, ctx, "failed", challenge=challenge, reason="too_many_wrong")
    session.flush()
    return _finish(session, clock, ctx, "wrong_code", challenge=challenge)
