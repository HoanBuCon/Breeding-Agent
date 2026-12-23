"""Server-sent events of a conversation (``GET /conversations/{public_id}/events``).

Each frame has ``event: <type>`` and ``data: <JSON of the model>``. ``approval_decided`` and
``ticket_status_changed`` come from the outbox and carry the outbox id as the SSE ``id``.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from helpdesk.api.schemas.common import UiActionName
from helpdesk.models.enums import (
    TicketStatus,
)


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
