"""The ticket sync with an external system."""

from datetime import datetime

from pydantic import BaseModel, Field

from helpdesk.core.config import TicketDesk
from helpdesk.models.enums import SyncState


class SyncOverviewOut(BaseModel):
    ticket_desk: TicketDesk
    enabled: bool = Field(description="False when tickets stay here (``core``)")
    last_run_started_at: datetime | None
    last_run_finished_at: datetime | None
    last_error: str | None = Field(description="Why the last run stopped; null when it did not")
    pending: int = Field(description="Tickets waiting to be copied or copied again")
    synced: int
    failed: int
    conflict: int


class SyncTicketOut(BaseModel):
    ticket_number: str
    subject: str
    state: SyncState
    external_id: str | None
    attempts: int
    next_attempt_at: datetime | None
    last_error: str | None
    synced_at: datetime | None
    requester_attached: bool


class SyncTicketPage(BaseModel):
    items: list[SyncTicketOut]
    total: int = Field(description="Tickets that match, before ``limit``/``offset``")


class SyncRetryOut(BaseModel):
    retried: int
