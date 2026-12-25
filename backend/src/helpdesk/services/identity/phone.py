"""Registered phones, and the simulated phone page (demo mode): messages of one device, opened
with its own token.

The token is the only key: there is no list of devices. The caller checks DEMO_MODE.
"""

from dataclasses import dataclass

from sqlalchemy import SQLColumnExpression, func, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.db import lock_text_key
from helpdesk.core.errors import DomainError
from helpdesk.core.security import Secret, demo_phone_token, hash_token
from helpdesk.models.conversations import Conversation
from helpdesk.models.enums import DeviceKind, ExternalOperationKind, ExternalOperationState
from helpdesk.models.integration import ExternalOperation
from helpdesk.models.org import DeviceMessage, Employee, OtpChallenge, RegisteredDevice

MAX_PHONE_MESSAGES = 50


def _normalized(number: str) -> str:
    digits = number.replace(" ", "")
    return f"+84{digits[1:]}" if digits.startswith("0") else digits


def _normalized_column(column: SQLColumnExpression[str]) -> SQLColumnExpression[str]:
    return func.regexp_replace(func.replace(column, " ", ""), "^0", "+84")


def same_number(first: str, second: str) -> bool:
    return _normalized(first) == _normalized(second)


def require_free_number(session: Session, phone_number: str, *, employee_id: int) -> None:
    """Raise DomainError when the number is the active phone of somebody else, or is about to be
    (a new hire still being made on the external account system). Call it in the transaction that
    registers the number. The message never says whose it is."""
    number = _normalized(phone_number)
    lock_text_key(session, f"device-number:{number}")
    registered = select(RegisteredDevice.id).where(
        RegisteredDevice.employee_id != employee_id,
        RegisteredDevice.kind == DeviceKind.PHONE.value,
        RegisteredDevice.is_active.is_(True),
        _normalized_column(RegisteredDevice.address) == number,
    )
    reserved = select(ExternalOperation.id).where(
        ExternalOperation.employee_id != employee_id,
        ExternalOperation.kind == ExternalOperationKind.ONBOARD.value,
        ExternalOperation.state == ExternalOperationState.PENDING.value,
        _normalized_column(ExternalOperation.params["phone_number"].astext) == number,
    )
    if session.scalars(registered).first() or session.scalars(reserved).first():
        raise DomainError(
            "phone_number_unavailable",
            "Không đăng ký được số điện thoại này. Hãy kiểm tra lại số của nhân viên.",
        )


def demo_phone_hash(employee: Employee, demo_phone_secret: Secret | None) -> str | None:
    """``demo_phone_secret`` (demo mode only) also gives the phone its simulated page."""
    if demo_phone_secret is None:
        return None
    return hash_token(demo_phone_token(demo_phone_secret, employee.code))


def register_phone(
    session: Session,
    employee_id: int,
    phone_number: str,
    clock: Clock,
    token_hash: str | None,
) -> RegisteredDevice:
    device = RegisteredDevice(
        employee_id=employee_id,
        kind=DeviceKind.PHONE.value,
        address=phone_number,
        phone_token_hash=token_hash,
        is_active=True,
        registered_at=clock.now(),
    )
    session.add(device)
    session.flush()
    return device


@dataclass(frozen=True, slots=True)
class PhoneView:
    owner_code: str
    owner_name: str
    messages: list[DeviceMessage]


def reachable_tokens(session: Session, tokens: list[str]) -> set[str]:
    """Those of ``tokens`` that open a phone page."""
    by_hash = {hash_token(token): token for token in tokens}
    hashes = session.scalars(
        select(RegisteredDevice.phone_token_hash).where(
            RegisteredDevice.phone_token_hash.in_(by_hash),
            RegisteredDevice.is_active.is_(True),
        )
    )
    return {by_hash[value] for value in hashes if value is not None}


def token_of_conversation(session: Session, conversation_id: int, secret: Secret) -> str | None:
    """The phone page of the person this conversation is about: whom its newest code was sent to,
    else who is logged in. Demo mode only: it opens that phone to whoever wrote the code."""
    employee_id = session.scalar(
        select(OtpChallenge.employee_id)
        .where(OtpChallenge.conversation_id == conversation_id)
        .order_by(OtpChallenge.id.desc())
        .limit(1)
    ) or session.scalar(
        select(Conversation.authenticated_employee_id).where(Conversation.id == conversation_id)
    )
    if employee_id is None:
        return None
    token = demo_phone_token(secret, session.get_one(Employee, employee_id).code)
    return token if reachable_tokens(session, [token]) else None


def read_phone(session: Session, token: str, *, after_id: int = 0) -> PhoneView | None:
    """Messages of the active device that owns ``token``, newest last; None for an unknown or
    deactivated device."""
    row = session.execute(
        select(RegisteredDevice, Employee)
        .join(Employee, Employee.id == RegisteredDevice.employee_id)
        .where(
            RegisteredDevice.phone_token_hash == hash_token(token),
            RegisteredDevice.is_active.is_(True),
        )
    ).first()
    if row is None:
        return None
    device, owner = row
    messages = session.scalars(
        select(DeviceMessage)
        .where(DeviceMessage.device_id == device.id, DeviceMessage.id > after_id)
        .order_by(DeviceMessage.id.desc())
        .limit(MAX_PHONE_MESSAGES)
    )
    return PhoneView(owner.code, owner.full_name, list(reversed(list(messages))))
