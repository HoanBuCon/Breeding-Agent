from datetime import datetime

from pydantic import BaseModel, Field

from helpdesk.models.enums import ApprovalStatus, TicketStatus


class TicketHit(BaseModel):
    number: str
    subject: str
    status: TicketStatus


class ConversationHit(BaseModel):
    public_id: str
    title: str | None = Field(description="Name the person gave it")
    preview: str = Field(description="Start of the first message")
    excerpt: str | None = Field(description="Part of the first message that matches, if any")
    started_at: datetime


class ApprovalHit(BaseModel):
    approval_number: str
    ticket_subject: str
    requester_name: str
    status: ApprovalStatus


class PersonHit(BaseModel):
    employee_code: str
    full_name: str
    department_name: str


class SearchOut(BaseModel):
    """At most five of each kind; a kind the caller has no page for is empty."""

    tickets: list[TicketHit]
    conversations: list[ConversationHit]
    approvals: list[ApprovalHit]
    people: list[PersonHit]
