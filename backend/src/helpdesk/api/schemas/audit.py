"""The audit log."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from helpdesk.models.enums import (
    AuditOutcome,
    Channel,
)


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
