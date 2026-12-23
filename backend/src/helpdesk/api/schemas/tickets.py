"""The requester's own tickets."""

from datetime import datetime

from pydantic import BaseModel, Field

from helpdesk.api.schemas.common import AGENT_SUMMARY_LABEL, Body
from helpdesk.models.enums import (
    AssignedGroup,
    Priority,
    RequesterVerification,
    TicketActorType,
    TicketCategory,
    TicketEventType,
    TicketStatus,
    TicketType,
)
from helpdesk.services.desk.ticket_reply import MAX_REPLY_CHARS
from helpdesk.services.tickets.filing import MAX_REASON_CHARS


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
    can_reply: bool = Field(
        description="Whether ``POST /tickets/{number}/reply`` is accepted now (FR-INT-08)"
    )
    duplicate_of: str | None = Field(
        description="The ticket this one duplicates; null unless that ticket is also the caller's"
    )
    description: str
    requester_verification: RequesterVerification
    agent_summary: str | None
    agent_summary_label: str = AGENT_SUMMARY_LABEL
    events: list[TicketEventOut]


class TicketPage(BaseModel):
    items: list[TicketSummaryOut]
    total: int = Field(description="Tickets that match the filter, before ``limit``/``offset``")


class ReopenRequest(Body):
    reason: str = Field(min_length=1, max_length=MAX_REASON_CHARS)


class ReplyRequest(Body):
    text: str = Field(min_length=1, max_length=MAX_REPLY_CHARS)


class TicketActionOut(BaseModel):
    ticket_number: str
    status: TicketStatus
    priority: Priority
    assigned_group: AssignedGroup


class ReopenedTicketOut(TicketActionOut):
    reopen_count: int
