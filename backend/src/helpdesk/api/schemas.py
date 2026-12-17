"""Request and response bodies. The TypeScript types of the web client are generated from them,
so names and field types are part of the contract."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from helpdesk.models.enums import AssignedGroup, Priority, TicketStatus

MAX_MESSAGE_CHARS = 4000
MAX_NOTE_CHARS = 1000
MAX_REOPEN_REASON_CHARS = 300  # services.tickets.MAX_REASON_CHARS
OTP_PATTERN = r"^[0-9]{6}$"
AGENT_SUMMARY_LABEL = "AI tóm tắt, chưa kiểm chứng"

IdentityLevelName = Literal["anonymous", "verified", "authenticated"]


class Body(BaseModel):
    """Requests are strict: an unknown field is an error, not something silently ignored."""

    model_config = ConfigDict(extra="forbid")


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody


class Health(BaseModel):
    status: Literal["ok"]
    demo_mode: bool


class LoginRequest(Body):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


class DemoLoginRequest(Body):
    employee_code: str = Field(min_length=1, max_length=20)


class ChangePasswordRequest(Body):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class UserOut(BaseModel):
    employee_code: str
    full_name: str
    title: str
    department_code: str
    department_name: str
    role: str
    is_it_staff: bool
    must_change_password: bool
    pending_approvals: int


class DemoAccountOut(BaseModel):
    employee_code: str
    username: str
    role: str
    purpose: str
    phone_token: str | None


class ConversationOut(BaseModel):
    public_id: str
    status: str
    identity_level: IdentityLevelName
    started_at: datetime
    awaiting_otp: bool


class ConversationListItem(BaseModel):
    public_id: str
    status: str
    started_at: datetime
    preview: str = Field(description="Start of the first message")


class MessageOut(BaseModel):
    seq: int
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime


class SendMessageRequest(Body):
    text: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)


class SubmitOtpRequest(Body):
    code: str = Field(pattern=OTP_PATTERN)


class TurnOut(BaseModel):
    """Answer of one turn. ``reply`` is null while the turn waits for a code: ``ui_action`` is
    then ``otp_input`` and the client shows the code box."""

    reply: str | None
    ui_action: str | None


class HandoffOut(BaseModel):
    reply: str
    ticket_number: str | None


class TicketSummaryOut(BaseModel):
    number: str
    type: str
    subject: str
    category: str
    subcategory: str
    priority: str
    status: str
    assigned_group: str
    escalated: bool
    sla_breached: bool
    sla_resolve_due: datetime
    created_at: datetime
    updated_at: datetime


class TicketEventOut(BaseModel):
    event_type: str
    actor_type: str
    payload: dict[str, object]
    created_at: datetime


class MyTicketOut(TicketSummaryOut):
    reopen_until: datetime | None = Field(
        description="Until when the requester can reopen it (FR-TKT-08); null unless resolved"
    )
    description: str
    requester_verification: str
    agent_summary: str | None
    agent_summary_label: str = AGENT_SUMMARY_LABEL
    events: list[TicketEventOut]


class DeskTicketSummaryOut(TicketSummaryOut):
    assignee_code: str | None
    assignee_name: str | None


class DeskTicketOut(DeskTicketSummaryOut):
    description: str
    agent_summary: str | None
    agent_summary_label: str = AGENT_SUMMARY_LABEL
    requester_verification: str
    requester_code: str | None
    requester_name: str | None
    impact: str | None
    urgency: str | None
    priority_confirmed: bool
    channel: str
    sla_response_due: datetime
    sla_paused_since: datetime | None
    reopen_count: int
    events: list[TicketEventOut]


class DeskTicketPage(BaseModel):
    items: list[DeskTicketSummaryOut]
    total: int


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


class ReopenRequest(Body):
    reason: str = Field(min_length=1, max_length=MAX_REOPEN_REASON_CHARS)


class TicketActionOut(BaseModel):
    ticket_number: str
    status: str
    priority: str
    assigned_group: AssignedGroup


class ReopenedTicketOut(TicketActionOut):
    reopen_count: int


class ApprovalSummaryOut(BaseModel):
    approval_number: str
    ticket_number: str
    requester_code: str
    requester_name: str
    requester_verification: str = Field(
        description="Set by the server: how sure the system is of who asked"
    )
    justification: str = Field(description="The requester's own words, unchanged")
    created_at: datetime
    expires_at: datetime
    details: dict[str, str | None] = Field(description="What is asked for, depends on the type")


class ApprovalDetailOut(ApprovalSummaryOut):
    action_type: str
    status: str
    decision_note: str | None
    decided_at: datetime | None
    ticket_subject: str
    ticket_description: str
    ticket_summary: str | None
    ticket_summary_label: str = AGENT_SUMMARY_LABEL


class ApprovalList(BaseModel):
    items: list[ApprovalSummaryOut]
    pending_count: int


class DecisionRequest(Body):
    approve: bool
    note: str | None = Field(default=None, max_length=MAX_NOTE_CHARS)


class DecisionOut(BaseModel):
    approval_number: str
    approval_status: str
    ticket_number: str
    ticket_status: str


class PhoneMessageOut(BaseModel):
    id: int
    kind: str
    body: str | None
    created_at: datetime


class PhoneOut(BaseModel):
    owner_code: str
    owner_name: str
    messages: list[PhoneMessageOut]
