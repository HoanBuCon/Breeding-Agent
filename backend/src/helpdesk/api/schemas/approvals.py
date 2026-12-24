"""Approvals."""

from datetime import datetime

from pydantic import BaseModel, Field

from helpdesk.api.schemas.common import AGENT_SUMMARY_LABEL, Body
from helpdesk.models.enums import (
    ApprovalActionType,
    ApprovalStatus,
    RequesterVerification,
    TicketStatus,
)
from helpdesk.services.requests.approvals import MAX_NOTE_CHARS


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


class DepartmentRequestOut(BaseModel):
    approval_number: str
    requester_code: str
    requester_name: str
    resource_name: str | None
    approver_name: str
    status: ApprovalStatus
    created_at: datetime


class DepartmentRequestList(BaseModel):
    items: list[DepartmentRequestOut]
    total: int = Field(description="Before ``limit``/``offset``")


class DecisionRequest(Body):
    approve: bool
    note: str | None = Field(default=None, max_length=MAX_NOTE_CHARS)


class DecisionOut(BaseModel):
    approval_number: str
    approval_status: ApprovalStatus
    ticket_number: str
    ticket_status: TicketStatus
    manual_ticket_number: str | None = Field(
        default=None,
        description="The IT ticket when the approved change has to be made by hand",
    )
