"""The ticket sync with an external system."""

from datetime import datetime

from pydantic import BaseModel, Field

from helpdesk.core.config import TicketDesk
from helpdesk.models.enums import SyncConflictKind, SyncState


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
    skipped: int = Field(description="Ended before the switch and not copied there")
    recorded_conflicts: int = Field(
        description="Entries of ``GET /desk/sync/conflicts``: changes overridden or left alone"
    )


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


class SyncConflictOut(BaseModel):
    ticket_number: str
    subject: str
    kind: SyncConflictKind
    core_value: str | None = Field(description="The status or priority here at that moment")
    external_value: str | None = Field(description="The status or priority read from outside")
    created_at: datetime


class SyncConflictPage(BaseModel):
    items: list[SyncConflictOut]
    total: int


class SyncRetryOut(BaseModel):
    retried: int
