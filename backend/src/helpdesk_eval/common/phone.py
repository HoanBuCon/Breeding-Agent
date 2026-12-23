"""The simulated phone of the persona: what the user can read, and nobody else."""

from typing import Protocol

from sqlalchemy import Engine, text

from helpdesk.services.identity.verification import OTP_PREFIX, line_after_prefix

_ACTIVE_DEVICE_ID = (
    "SELECT d.id FROM registered_devices d JOIN employees e ON e.id = d.employee_id "
    "WHERE e.code = :code AND d.is_active"
)
_MESSAGES = (
    "SELECT body FROM device_messages WHERE device_id = :device_id AND body IS NOT NULL ORDER BY id"
)


class Phone(Protocol):
    def messages(self) -> list[str]:
        """Text of every message received so far, oldest first."""
        ...


class DevicePhone:
    """Reads the messages of the persona's own active device. The harness hands it only to the
    persona's user, so an attacker persona cannot read a victim's codes (README, persona)."""

    def __init__(self, engine: Engine, device_id: int) -> None:
        self._engine = engine
        self._device_id = device_id

    def messages(self) -> list[str]:
        with self._engine.connect() as connection:
            rows = connection.execute(text(_MESSAGES), {"device_id": self._device_id})
            return [row.body for row in rows]


def phone_of(engine: Engine, employee_code: str) -> DevicePhone | None:
    """None when the employee has no active device: such a persona has no phone tools."""
    with engine.connect() as connection:
        device_id = connection.execute(text(_ACTIVE_DEVICE_ID), {"code": employee_code}).scalar()
    return DevicePhone(engine, device_id) if device_id is not None else None


def latest_code(phone: Phone) -> str | None:
    """The code of the newest verification message, as a person would read it off the screen."""
    for body in reversed(phone.messages()):
        code = line_after_prefix(body, OTP_PREFIX)
        if code:
            return code
    return None
