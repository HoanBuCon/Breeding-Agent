"""The simulated phone page."""

from datetime import datetime

from pydantic import BaseModel

from helpdesk.models.enums import (
    DeviceMessageKind,
)


class PhoneMessageOut(BaseModel):
    id: int
    kind: DeviceMessageKind
    body: str | None
    created_at: datetime


class PhoneOut(BaseModel):
    owner_code: str
    owner_name: str
    messages: list[PhoneMessageOut]
