"""The demo pages: phones, internal documents, people and rights (demo mode only)."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from helpdesk.contract.enums import EmployeeRole
from helpdesk.models.enums import (
    AccountStatus,
    EmploymentStatus,
    LockReason,
    ResourceType,
    Sensitivity,
)


class DemoResourceOut(BaseModel):
    code: str
    name: str
    description: str
    type: ResourceType
    sensitivity: Sensitivity
    department_code: str | None = Field(description="Null for one the whole company shares")
    owner_code: str


class DemoGrantOut(BaseModel):
    group_code: str
    group_name: str
    resource_code: str | None = Field(description="Null for the group of a department")
    granted_via: str
    expires_at: datetime | None


class DemoScenarioOut(BaseModel):
    title: str
    signed_in: bool = Field(description="False: talk to the assistant without signing in")
    say: str | None = Field(description="What to type in the chat; null when it is not a chat")
    steps: list[str]
    expect: str


class DemoPersonOut(BaseModel):
    employee_code: str
    full_name: str
    title: str
    email: str
    department_code: str
    role: EmployeeRole
    is_head: bool
    is_privileged: bool
    direct_reports: int
    manager_code: str | None
    username: str | None
    employment_status: EmploymentStatus
    account_status: AccountStatus | None
    lock_reason: LockReason | None
    phone_token: str | None = Field(description="Opens the simulated phone; null without one")
    purpose: str | None = Field(description="Why a persona exists; null for the other employees")
    grants: list[DemoGrantOut]
    owned_resource_codes: list[str]
    owned_item_names: list[str]
    scenarios: list[DemoScenarioOut]


class DemoDepartmentOut(BaseModel):
    code: str
    name: str


class DemoCompanyOut(BaseModel):
    departments: list[DemoDepartmentOut]
    people: list[DemoPersonOut]
    resources: list[DemoResourceOut]


class DemoAudienceOut(BaseModel):
    type: Literal["department", "role"]
    value: str


class DemoSectionOut(BaseModel):
    number: int = Field(description="The one a citation of the assistant names")
    heading: str
    text: str


class DemoDocumentOut(BaseModel):
    code: str
    title: str
    kind: str
    visibility: Literal["public", "internal", "restricted"]
    audience: list[DemoAudienceOut] = Field(description="Who may read a restricted document")
    owner_code: str | None
    version: str
    effective_date: date
    sections: list[DemoSectionOut]
