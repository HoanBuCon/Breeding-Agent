"""Paths, bodies and time limits of the internal API (SERVICE_SPLIT section 5). Turn tokens,
document scopes and conversation text are always in the body, never in the address."""

from dataclasses import dataclass, field
from typing import Annotated, Any, Literal

from pydantic import Field

from helpdesk.contract.agent_client import DocumentScope, LlmSpend, Turn, TurnReply
from helpdesk.contract.core_client import AskedCall
from helpdesk.contract.tools import (
    BatchResult,
    LookupNeeded,
    LookupOutcome,
    ToolCall,
    ToolInfo,
    ToolResult,
)

API_VERSION = "1"
MOUNT_PATH = "/internal"
VERSION_PREFIX = "/v1"
PREFIX = MOUNT_PATH + VERSION_PREFIX
KEY_HEADER = "X-Internal-Key"
NDJSON = "application/x-ndjson"

# A turn that has nothing to say still sends a line this often ...
HEARTBEAT_SECONDS = 5.0
# ... so silence this long means the other side is gone: several missed lines.
STREAM_SILENCE_SECONDS = 30.0
CONNECT_TIMEOUT_SECONDS = 5.0
# A batch of tool calls may wait for an external system more than once.
CORE_CALL_TIMEOUT_SECONDS = 90.0

BUSY = "conversation_busy"
TURN_REJECTED = "turn_rejected"
UNAUTHORIZED = "unauthorized"


class CorePath:
    CATALOGUE = "/catalogue"
    BEGIN = "/turns/begin"
    ACKNOWLEDGE = "/turns/acknowledge"
    EXECUTE = "/turns/execute"
    RECORDED = "/turns/recorded"
    ESCALATE = "/turns/escalate"
    RELEASE = "/turns/release"


class AgentPath:
    HEALTH = "/health"
    HANDSHAKE = "/handshake"
    MESSAGE = "/turns/message"
    CODE = "/turns/code"
    HANDOFF = "/turns/handoff"
    AWAITS_CODE = "/threads/awaits-code"
    HISTORY = "/history"
    RECORD = "/conversations/{conversation_id}/record"
    SPEND = "/spend"
    READABLE = "/documents/readable"


@dataclass(frozen=True)
class TurnText:
    token: str = field(repr=False)
    text: str | None


@dataclass(frozen=True)
class Acknowledge:
    token: str = field(repr=False)
    event_ids: list[int]


@dataclass(frozen=True)
class BatchRequest:
    token: str = field(repr=False)
    message_id: int
    calls: list[ToolCall]
    writes_left: int
    doc_calls_left: int
    lookups: dict[str, LookupOutcome] | None


@dataclass(frozen=True)
class BatchReply:
    """Exactly one of the two is set."""

    batch: BatchResult | None = None
    lookup_needed: LookupNeeded | None = None


@dataclass(frozen=True)
class RecordedRequest:
    token: str = field(repr=False)
    asked: list[AskedCall]


@dataclass(frozen=True)
class Recorded:
    results: list[ToolResult | None]


@dataclass(frozen=True)
class Escalate:
    token: str = field(repr=False)
    reason: str


@dataclass(frozen=True)
class Escalated:
    ticket_number: str | None


@dataclass(frozen=True)
class Release:
    token: str = field(repr=False)
    text: str
    rejected_refs: list[str]


@dataclass(frozen=True)
class Released:
    text: str


@dataclass(frozen=True)
class Catalogue:
    tools: list[ToolInfo]


@dataclass(frozen=True)
class Handshake:
    data_code: str | None


@dataclass(frozen=True)
class MessageTurn:
    turn: Turn
    text: str
    code_is_live: bool


@dataclass(frozen=True)
class CodeTurn:
    turn: Turn
    status: str


@dataclass(frozen=True)
class HandoffNote:
    turn: Turn
    text: str


@dataclass(frozen=True)
class ThreadRef:
    thread_id: str


@dataclass(frozen=True)
class AwaitsCode:
    awaiting: bool


@dataclass(frozen=True)
class HistoryRequest:
    conversation_id: int
    scope: DocumentScope
    limit: int
    before_seq: int | None


@dataclass(frozen=True)
class SpendRequest:
    conversation_ids: list[int]


@dataclass(frozen=True)
class Spend:
    by_conversation: dict[int, LlmSpend]


@dataclass(frozen=True)
class ScopeRequest:
    scope: DocumentScope


@dataclass(frozen=True)
class ReadableDocuments:
    codes: list[str]


# The lines of the response to a turn. The last one is a reply or an error.
@dataclass(frozen=True)
class EventFrame:
    event: dict[str, Any]
    type: Literal["event"] = "event"


@dataclass(frozen=True)
class HeartbeatFrame:
    type: Literal["heartbeat"] = "heartbeat"


@dataclass(frozen=True)
class ReplyFrame:
    reply: TurnReply
    type: Literal["reply"] = "reply"


@dataclass(frozen=True)
class ErrorFrame:
    code: Literal["turn_rejected", "unavailable"]
    type: Literal["error"] = "error"


TurnFrame = EventFrame | HeartbeatFrame | ReplyFrame | ErrorFrame
TaggedTurnFrame = Annotated[TurnFrame, Field(discriminator="type")]
FRAME_MODELS = (EventFrame, HeartbeatFrame, ReplyFrame, ErrorFrame)
