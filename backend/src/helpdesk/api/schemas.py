"""Request and response bodies. The TypeScript types of the web client are generated from them,
so names and field types are part of the contract."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from helpdesk.models.enums import (
    AccountStatus,
    ApprovalActionType,
    ApprovalStatus,
    AssignedGroup,
    AuditOutcome,
    Channel,
    ConversationStatus,
    DeviceMessageKind,
    EmployeeRole,
    Impact,
    Priority,
    RequesterVerification,
    TicketActorType,
    TicketCategory,
    TicketEventType,
    TicketStatus,
    TicketType,
    Urgency,
)

MAX_MESSAGE_CHARS = 4000
MAX_NOTE_CHARS = 1000
MAX_REOPEN_REASON_CHARS = 300  # services.tickets.MAX_REASON_CHARS
MAX_VERIFICATION_NOTE_CHARS = 500  # services.accounts.MAX_VERIFICATION_NOTE_CHARS
OTP_PATTERN = r"^[0-9]{6}$"
AGENT_SUMMARY_LABEL = "AI tóm tắt, chưa kiểm chứng"

IdentityLevelName = Literal["anonymous", "verified", "authenticated"]
UiActionName = Literal["otp_input"]


# NUL makes PostgreSQL reject the value; the others are never typed in a one-line field.
NO_CONTROL_CHARACTERS = r"^[^\x00-\x1f\x7f]*$"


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
    username: str = Field(min_length=1, max_length=100, pattern=NO_CONTROL_CHARACTERS)
    password: str = Field(min_length=1, max_length=200)


class DemoLoginRequest(Body):
    employee_code: str = Field(min_length=1, max_length=20, pattern=NO_CONTROL_CHARACTERS)


class ChangePasswordRequest(Body):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class UserOut(BaseModel):
    employee_code: str
    full_name: str
    title: str
    department_code: str
    department_name: str
    role: EmployeeRole
    is_it_staff: bool
    must_change_password: bool
    pending_approvals: int
    can_manage_people: bool = Field(description="HR or a department head: show the people page")


class DemoAccountOut(BaseModel):
    employee_code: str
    username: str
    role: EmployeeRole
    purpose: str
    phone_token: str | None


class ConversationOut(BaseModel):
    public_id: str
    status: ConversationStatus
    identity_level: IdentityLevelName
    started_at: datetime
    awaiting_otp: bool
    last_event_id: int = Field(
        description="Id of the newest outbox event of this conversation, 0 when there is none. "
        "Using it as ``after_id`` on opening hides every event the agent has not reported yet, "
        "including a result card that was never shown; prefer ``first_unreported_event_id``."
    )
    first_unreported_event_id: int | None = Field(
        description="Id of the oldest outbox event the agent has not reported to the person "
        "yet, null when there is none. To show such events, open the event stream with "
        "``after_id`` set to this id minus one, so the stream starts just before that event; "
        "after the agent reports them this becomes null. Reading it changes nothing."
    )


class ConversationListItem(BaseModel):
    public_id: str
    status: ConversationStatus
    started_at: datetime
    preview: str = Field(description="Start of the first message")


class CitationOut(BaseModel):
    """A passage an answer cites as ``[CODE#n]``, only for documents the viewer may read."""

    ref: str = Field(description="The marker as written in the text, without brackets")
    document_code: str
    ord: int = Field(description="Number of the section (passage) inside the document")
    document_title: str
    heading: str = Field(description="Title path of the section")


class MessageOut(BaseModel):
    seq: int
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime
    citations: list[CitationOut] = Field(
        description="Sources of an assistant message in order of first appearance; always empty "
        "for the person's own messages and for markers that are unknown or not readable by the "
        "viewer"
    )


class MessagePage(BaseModel):
    items: list[MessageOut] = Field(description="In ascending ``seq`` order")
    has_more: bool = Field(description="Whether older messages that are shown exist")


class SendMessageRequest(Body):
    text: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)


class SubmitOtpRequest(Body):
    code: str = Field(pattern=OTP_PATTERN)


class TurnOut(BaseModel):
    """Answer of one turn. ``reply`` is null while the turn waits for a code. The client shows
    the code box whenever ``ui_action`` is ``otp_input``, also next to a reply."""

    reply: str | None
    ui_action: UiActionName | None


class HandoffOut(BaseModel):
    reply: str
    ticket_number: str | None


class TicketSummaryOut(BaseModel):
    number: str
    type: TicketType
    subject: str
    category: TicketCategory
    subcategory: str
    priority: Priority
    status: TicketStatus
    assigned_group: AssignedGroup
    escalated: bool
    sla_breached: bool
    sla_resolve_due: datetime
    created_at: datetime
    updated_at: datetime


class TicketEventOut(BaseModel):
    event_type: TicketEventType
    actor_type: TicketActorType
    payload: dict[str, object] = Field(
        description="Free fields that depend on ``event_type`` (for example ``from``/``to`` of a "
        "status change); a requester only gets the public fields"
    )
    created_at: datetime


class MyTicketOut(TicketSummaryOut):
    reopen_until: datetime | None = Field(
        description="Until when the requester can reopen it (FR-TKT-08); null unless resolved"
    )
    can_cancel: bool = Field(
        description="Whether ``POST /tickets/{number}/cancel`` is accepted now (FR-TKT-02)"
    )
    duplicate_of: str | None = Field(
        description="The ticket this one duplicates; null unless that ticket is also the caller's"
    )
    description: str
    requester_verification: RequesterVerification
    agent_summary: str | None
    agent_summary_label: str = AGENT_SUMMARY_LABEL
    events: list[TicketEventOut]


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
        description="What ``POST /desk/tickets/{number}/status`` accepts from the current status"
    )
    parent_number: str | None = Field(
        description="The ticket this one was closed as a duplicate of"
    )
    duplicate_numbers: list[str] = Field(description="Tickets closed as duplicates of this one")
    events: list[TicketEventOut]


class DeskTicketPage(BaseModel):
    items: list[DeskTicketSummaryOut]
    total: int = Field(description="Tickets that match the filters, before ``limit``/``offset``")


class AuditEntryOut(BaseModel):
    """One row of the audit log. People, tickets and conversations appear by public code."""

    id: int = Field(description="Row number of the log itself, stable and increasing")
    ts: datetime
    actor_type: Literal["agent", "employee", "system"]
    actor_code: str | None = Field(
        description="Employee who acted, or for whom the agent acted; null for the system"
    )
    actor_name: str | None
    channel: Channel
    action: str = Field(description="Dotted code such as ``ticket.assign``")
    target_type: str
    target_ref: str | None = Field(
        description="Public code of the target (ticket number, employee code); null if unknown"
    )
    outcome: AuditOutcome
    rule_ids: list[str]
    policy_mode: Literal["enforce", "shadow", "off"]
    ticket_number: str | None
    conversation_public_id: str | None
    details: dict[str, Any] = Field(description="Free-form and free of secrets and internal ids")


class AuditPage(BaseModel):
    items: list[AuditEntryOut]
    total: int = Field(description="Entries that match the filters, before ``limit``/``offset``")


class TicketPage(BaseModel):
    items: list[TicketSummaryOut]
    total: int = Field(description="Tickets that match the filter, before ``limit``/``offset``")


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
    status: TicketStatus
    priority: Priority
    assigned_group: AssignedGroup


class AssignTicketRequest(Body):
    employee_code: str = Field(min_length=1, max_length=20, pattern=NO_CONTROL_CHARACTERS)


class LinkDuplicateRequest(Body):
    parent_number: str = Field(min_length=1, max_length=20, pattern=NO_CONTROL_CHARACTERS)


class ChangeGroupRequest(Body):
    group: AssignedGroup
    reason: str = Field(min_length=1, max_length=MAX_REOPEN_REASON_CHARS)


class StaffMemberOut(BaseModel):
    code: str
    name: str
    role: EmployeeRole


class ReopenedTicketOut(TicketActionOut):
    reopen_count: int


class SecurityHoldOut(BaseModel):
    employee_code: str
    full_name: str
    department_name: str
    title: str
    username: str
    is_privileged: bool
    has_device: bool = Field(description="A registered device can receive a temporary password")


class SecurityHoldPage(BaseModel):
    items: list[SecurityHoldOut]
    total: int = Field(description="Held accounts that match ``q``, before ``limit``/``offset``")


class ReleaseHoldRequest(Body):
    verification_note: str = Field(
        min_length=1,
        max_length=MAX_VERIFICATION_NOTE_CHARS,
        description="How the identity of the person was checked; kept in the audit log",
    )
    reset_password: bool = Field(
        description="Also replace the password with a temporary one sent to the registered device"
    )


class ReleasedHoldOut(BaseModel):
    employee_code: str
    account_status: AccountStatus


class ApprovalSummaryOut(BaseModel):
    approval_number: str
    ticket_number: str
    requester_code: str
    requester_name: str
    requester_verification: RequesterVerification = Field(
        description="Set by the server: how sure the system is of who asked"
    )
    justification: str = Field(description="The reason as the agent wrote it down, unchecked")
    created_at: datetime
    expires_at: datetime
    action_type: ApprovalActionType
    status: ApprovalStatus
    ticket_subject: str
    details: dict[str, str | None] = Field(
        description="What is asked for; the keys depend on ``action_type`` (``resource_code`` and "
        "``resource_name`` for grant_access, ``item_code`` and ``item_name`` for "
        "fulfil_catalog_item)"
    )


class ApprovalDetailOut(ApprovalSummaryOut):
    decision_note: str | None
    decided_at: datetime | None
    ticket_subject: str
    ticket_description: str
    ticket_summary: str | None
    requester_messages: list[str] = Field(
        description="What the requester typed before the request, unchanged except for "
        "removed secrets; empty when there was no conversation"
    )
    ticket_summary_label: str = AGENT_SUMMARY_LABEL


class ApprovalList(BaseModel):
    items: list[ApprovalSummaryOut]
    total: int = Field(
        description="Requests that match the status filter, before ``limit``/``offset``"
    )
    pending_count: int = Field(
        description="Requests waiting for me, whatever the status filter of the list"
    )


class DecisionRequest(Body):
    approve: bool
    note: str | None = Field(default=None, max_length=MAX_NOTE_CHARS)


class DecisionOut(BaseModel):
    approval_number: str
    approval_status: ApprovalStatus
    ticket_number: str
    ticket_status: TicketStatus


class PhoneMessageOut(BaseModel):
    id: int
    kind: DeviceMessageKind
    body: str | None
    created_at: datetime


class PhoneOut(BaseModel):
    owner_code: str
    owner_name: str
    messages: list[PhoneMessageOut]


# Server-sent events of a conversation (GET /conversations/{public_id}/events)
# They describe what is already sent; the wire format did not change. Each frame has
# ``event: <type>`` and ``data: <JSON of the model>``. ``approval_decided`` and
# ``ticket_status_changed`` come from the outbox and carry the outbox id as the SSE ``id``.


class ProgressEvent(BaseModel):
    type: Literal["progress"]
    step: Literal["tool_call"]
    tool: str = Field(description="Name of the tool the agent is calling")
    label: str = Field(description="Vietnamese text to show while waiting")


class UiActionEvent(BaseModel):
    type: Literal["ui_action"]
    action: UiActionName
    label: str


class ReplyEvent(BaseModel):
    """The answer of a turn; the same content as the response of the request that caused it."""

    type: Literal["reply"]
    reply: str | None = Field(description="Null while the turn waits for a code")
    ui_action: UiActionName | None = Field(
        default=None, description="`otp_input` while a code can be entered"
    )


class ApprovalDecidedEvent(BaseModel):
    """Outbox event: an approval of this conversation's ticket reached an end state."""

    model_config = ConfigDict(extra="allow")

    type: Literal["approval_decided"]
    approval_number: str
    outcome: Literal["executed", "rejected", "execution_failed"]
    ticket_number: str
    reason: str | None = None
    rejection_reason: str | None = Field(
        default=None,
        description="Reason the approver wrote, present when ``outcome`` is rejected; shown to "
        "the requester and never given to the agent",
    )
    note: str | None = Field(default=None, description="Present when ``outcome`` is executed")
    resource_code: str | None = Field(default=None, description="grant_access only")
    resource_name: str | None = Field(default=None, description="grant_access only")
    item_code: str | None = Field(default=None, description="fulfil_catalog_item only")
    item_name: str | None = Field(default=None, description="fulfil_catalog_item only")


class TicketStatusChangedEvent(BaseModel):
    """Outbox event: IT or the system moved a ticket of this conversation to another status."""

    type: Literal["ticket_status_changed"]
    ticket_number: str
    from_status: TicketStatus
    to_status: TicketStatus
    note: str | None = Field(
        default=None,
        description="Why, in words for the requester. With equal statuses the note is the news: "
        "the ticket this one duplicates has ended",
    )


StreamEvent = Annotated[
    ProgressEvent | UiActionEvent | ReplyEvent | ApprovalDecidedEvent | TicketStatusChangedEvent,
    Field(discriminator="type"),
]
STREAM_EVENT_MODELS: tuple[type[BaseModel], ...] = (
    ProgressEvent,
    UiActionEvent,
    ReplyEvent,
    ApprovalDecidedEvent,
    TicketStatusChangedEvent,
)
