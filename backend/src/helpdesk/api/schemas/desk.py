"""The IT desk: queue, ticket actions and locked accounts."""

from datetime import datetime

from pydantic import BaseModel, Field

from helpdesk.api.schemas.common import (
    AGENT_SUMMARY_LABEL,
    NO_CONTROL_CHARACTERS,
    Body,
    OperationStatus,
)
from helpdesk.api.schemas.people import MobileNumber
from helpdesk.api.schemas.tickets import TicketEventOut, TicketSummaryOut
from helpdesk.contract.enums import EmployeeRole
from helpdesk.models.enums import (
    AccountStatus,
    AssignedGroup,
    Channel,
    DeviceVerification,
    Impact,
    LockReason,
    Priority,
    RequesterVerification,
    TicketStatus,
    Urgency,
)
from helpdesk.services.identity.accounts import MAX_VERIFICATION_NOTE_CHARS
from helpdesk.services.tickets.filing import MAX_REASON_CHARS

MAX_NOTE_CHARS = 1000


class DeskTicketSummaryOut(TicketSummaryOut):
    requester_code: str | None = Field(description="Null when nobody was identified (anonymous)")
    requester_name: str | None
    assignee_code: str | None
    assignee_name: str | None


class DeskTicketOut(DeskTicketSummaryOut):
    description: str
    agent_summary: str | None
    agent_summary_label: str = AGENT_SUMMARY_LABEL
    requester_messages: list[str] = Field(
        description="What the requester typed before the ticket, unchanged except for "
        "removed secrets; empty when there was no conversation"
    )
    requester_verification: RequesterVerification
    impact: Impact | None
    urgency: Urgency | None
    priority_confirmed: bool
    channel: Channel
    sla_response_due: datetime
    sla_paused_since: datetime | None
    reopen_count: int
    next_statuses: list[TicketStatus] = Field(
        description="What ``POST /desk/tickets/{number}/status`` accepts from the current status; "
        "empty while an external system is the ticket desk"
    )
    external_url: str | None = Field(
        description="The ticket in the external system; null when it is not copied there"
    )
    external_assignee_name: str | None = Field(
        description="Who handles it in the external system, matched to IT staff here or not"
    )
    parent_number: str | None = Field(
        description="The ticket this one was closed as a duplicate of"
    )
    duplicate_numbers: list[str] = Field(description="Tickets closed as duplicates of this one")
    events: list[TicketEventOut]


class DeskTicketPage(BaseModel):
    items: list[DeskTicketSummaryOut]
    total: int = Field(description="Tickets that match the filters, before ``limit``/``offset``")


class TriageRequest(Body):
    priority: Priority | None = Field(
        default=None, description="Corrected priority; null confirms the one the system computed"
    )
    note: str | None = Field(default=None, max_length=MAX_NOTE_CHARS)


class ChangeStatusRequest(Body):
    status: TicketStatus
    note: str | None = Field(default=None, max_length=MAX_NOTE_CHARS)


class AddNoteRequest(Body):
    text: str = Field(min_length=1, max_length=MAX_NOTE_CHARS)


class AssignTicketRequest(Body):
    employee_code: str = Field(min_length=1, max_length=20, pattern=NO_CONTROL_CHARACTERS)


class LinkDuplicateRequest(Body):
    parent_number: str = Field(min_length=1, max_length=20, pattern=NO_CONTROL_CHARACTERS)


class ChangeGroupRequest(Body):
    group: AssignedGroup
    reason: str = Field(min_length=1, max_length=MAX_REASON_CHARS)


class StaffMemberOut(BaseModel):
    code: str
    name: str
    role: EmployeeRole


class LockedAccountOut(BaseModel):
    employee_code: str
    full_name: str
    department_name: str
    title: str
    username: str
    is_privileged: bool
    lock_reason: LockReason
    locked_until: datetime | None = Field(
        description="When a lock after wrong passwords ends by itself; null for a security hold"
    )
    has_device: bool = Field(description="A registered device can receive a temporary password")


class LockedAccountPage(BaseModel):
    items: list[LockedAccountOut]
    total: int = Field(description="Locked accounts that match ``q``, before ``limit``/``offset``")


class UnlockRequest(Body):
    verification_note: str = Field(
        min_length=1,
        max_length=MAX_VERIFICATION_NOTE_CHARS,
        description="How the identity of the person was checked; kept in the audit log",
    )
    reset_password: bool = Field(
        description="Also replace the password with a temporary one sent to the registered device"
    )


class UnlockedOut(BaseModel):
    status: OperationStatus = "done"
    employee_code: str
    account_status: AccountStatus | None = Field(
        default=None, description="Only when ``status`` is ``done``"
    )
    ticket_number: str | None = Field(
        default=None, description="The IT ticket of a change that failed or is made by hand"
    )


class ChangeDeviceRequest(Body):
    phone_number: MobileNumber = Field(max_length=20)
    verification_method: DeviceVerification
    verification_note: str = Field(min_length=1, max_length=MAX_VERIFICATION_NOTE_CHARS)
