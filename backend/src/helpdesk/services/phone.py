"""The simulated phone page (demo mode): messages of one device, opened with its own token.

The token is the only key: there is no list of devices. The caller checks DEMO_MODE.
"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.security import hash_token
from helpdesk.models.org import DeviceMessage, Employee, RegisteredDevice

MAX_PHONE_MESSAGES = 50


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
