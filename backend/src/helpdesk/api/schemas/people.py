"""Shapes of the people (joiner, mover, leaver) and my-access endpoints."""

import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field

from helpdesk.api.schemas.common import NO_CONTROL_CHARACTERS, Body, OperationStatus
from helpdesk.models.enums import (
    AccountStatus,
    EmploymentStatus,
    GrantedVia,
    ResourceType,
    Sensitivity,
)

PersonActionName = Literal["onboard", "transfer", "offboard"]

# A Vietnamese mobile number, or the unassigned 000 range the demo data uses.
_MOBILE = re.compile(r"(?:\+84|0)([35789]\d{8}|000\d{7})")


def _stored_form(value: str) -> str:
    """``+84 xxx xxx xxx``, the form registered devices are stored in."""
    match = _MOBILE.fullmatch(value.replace(" ", ""))
    if match is None:
        raise ValueError("not a Vietnamese mobile number")
    digits = match[1]
    return f"+84 {digits[:3]} {digits[3:6]} {digits[6:]}"


MobileNumber = Annotated[str, AfterValidator(_stored_form)]


class OnboardRequest(Body):
    phone_number: MobileNumber | None = Field(
        default=None,
        max_length=20,
        description="Required for a profile without a registered device, refused otherwise",
    )


class PersonOut(BaseModel):
    employee_code: str
    full_name: str
    title: str
    department_code: str
    department_name: str
    employment_status: EmploymentStatus
    account_status: AccountStatus | None
    has_device: bool
    actions: list[PersonActionName] = Field(description="Operations to offer for this person")


class PeoplePage(BaseModel):
    items: list[PersonOut]
    total: int


class DepartmentOut(BaseModel):
    code: str
    name: str


class TransferRequest(Body):
    department_code: str = Field(min_length=1, max_length=20, pattern=NO_CONTROL_CHARACTERS)


class JmlOut(BaseModel):
    """Unless ``status`` is ``done``, nothing is written down yet and the lists are empty."""

    status: OperationStatus = "done"
    employee_code: str
    ticket_number: str | None = None


class OnboardedOut(JmlOut):
    added_groups: list[str] = []
    delivered_to: str | None = Field(
        default=None, description="Kind of device the temporary password went to"
    )


class TransferredOut(JmlOut):
    from_department: str | None = None
    to_department: str | None = None
    removed_groups: list[str] = []
    added_groups: list[str] = []


class OffboardedOut(JmlOut):
    removed_groups: list[str] = []


class MyAccessOut(BaseModel):
    group_code: str
    group_name: str
    resource_code: str | None
    resource_name: str | None
    resource_type: ResourceType | None
    sensitivity: Sensitivity | None
    granted_via: GrantedVia
    granted_at: datetime
    expires_at: datetime | None = Field(description="None for access that does not run out")
    removable: bool = Field(description="False for department and company default groups")
    removal_pending: bool = Field(description="The account system has yet to take it away")


class OwnedResourceOut(BaseModel):
    resource_code: str
    resource_name: str
    holder_count: int


class AccessHolderOut(BaseModel):
    resource_code: str
    resource_name: str
    employee_code: str
    employee_name: str
    department_name: str
    granted_via: GrantedVia
    granted_at: datetime
    expires_at: datetime | None = Field(description="None for access that does not run out")


class AccessHolderList(BaseModel):
    items: list[AccessHolderOut]
    total: int = Field(description="Before ``limit``/``offset``")


RevokeStatus = Literal["revoked", "pending", "failed", "manual"]


class AccessRevokedOut(BaseModel):
    """``pending``: recorded, not done yet. ``failed``: an IT admin has the ticket. ``manual``:
    an IT admin has to do it by hand."""

    status: RevokeStatus
    resource_code: str
    ticket_number: str | None = None
