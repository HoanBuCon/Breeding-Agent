"""Conversations, messages and turns."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from helpdesk.api.schemas.common import NO_CONTROL_CHARACTERS, Body, IdentityLevelName, UiActionName
from helpdesk.models.enums import ConversationStatus

MAX_MESSAGE_CHARS = 4000
MAX_TITLE_CHARS = 80
OTP_PATTERN = r"^[0-9]{6}$"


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


class DemoPhoneOut(BaseModel):
    phone_token: str | None = Field(description="Null while no phone belongs to the conversation")


class ConversationListItem(BaseModel):
    public_id: str
    status: ConversationStatus
    started_at: datetime
    preview: str = Field(description="Start of the first message")
    title: str | None = Field(description="Name the person gave it")
    pinned: bool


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


class RenameConversationRequest(Body):
    title: str = Field(
        max_length=MAX_TITLE_CHARS,
        pattern=NO_CONTROL_CHARACTERS,
        description="Empty: back to the start of the first message",
    )


class PinConversationRequest(Body):
    pinned: bool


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
