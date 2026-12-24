"""What Core may ask of Agent 67."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

EventCallback = Callable[[dict[str, Any]], None]


@dataclass(frozen=True, slots=True)
class DocumentScope:
    """Whose documents may be read (BR-19), decided by Core. Missing parts mean fewer documents,
    never more; the default is an anonymous reader."""

    logged_in: bool = False
    department_code: str | None = None
    role: str | None = None


@dataclass(frozen=True, slots=True)
class Turn:
    """One turn that Core has opened. ``token`` proves it to Core and is opaque to Agent 67; the
    other fields say the same in the clear. None of this is kept in the graph state."""

    token: str = field(repr=False)
    conversation_id: int
    thread_id: str
    scope: DocumentScope


@dataclass(frozen=True, slots=True)
class TurnReply:
    """``text`` is None while the thread waits for the OTP."""

    text: str | None
    awaiting_code: bool = False


@dataclass(frozen=True, slots=True)
class CitedPassage:
    ref: str
    document_code: str
    ord: int
    document_title: str
    heading: str


@dataclass(frozen=True, slots=True)
class ShownMessage:
    seq: int
    role: str
    content: str
    created_at: datetime
    citations: tuple[CitedPassage, ...] = ()  # only those the reader may open


@dataclass(frozen=True, slots=True)
class HistoryPage:
    messages: tuple[ShownMessage, ...]
    has_more: bool


@dataclass(frozen=True, slots=True)
class TracedMessage:
    id: int
    seq: int
    role: str
    content: str
    tool_calls: list[dict[str, Any]] | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class TracedLlmCall:
    id: int
    purpose: str
    model: str
    prompt_tokens: int
    cache_hit_tokens: int
    completion_tokens: int
    cost_usd: float | None
    latency_ms: int
    finish_reason: str | None
    error: str | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class ConversationRecord:
    messages: tuple[TracedMessage, ...]
    llm_calls: tuple[TracedLlmCall, ...]


@dataclass(frozen=True, slots=True)
class LlmSpend:
    cost_usd: float
    unpriced_calls: int


class AgentClient(Protocol):
    """Out of reach, every method raises ``ServiceUnavailableError`` (FR-SVC-08). The caller holds
    the conversation lock around the methods that take a ``Turn``."""

    def send_message(
        self, turn: Turn, text: str, *, code_is_live: bool, on_event: EventCallback
    ) -> TurnReply:
        """Answer one message, already stripped of secrets. A thread that waits for a code stops
        waiting; ``code_is_live`` says whether that code can still be entered."""
        ...

    def code_checked(self, turn: Turn, status: str, *, on_event: EventCallback) -> TurnReply:
        """Go on after Core reached a final outcome for the code: resume the waiting thread, or
        start a turn when it no longer waits."""
        ...

    def note_handoff(self, turn: Turn, text: str) -> None:
        """Add Core's answer to the "talk to a technician" button to the history."""
        ...

    def awaits_code(self, thread_id: str) -> bool: ...

    def history(
        self,
        conversation_id: int,
        scope: DocumentScope,
        *,
        limit: int,
        before_seq: int | None = None,
    ) -> HistoryPage: ...

    def record_of(self, conversation_id: int) -> ConversationRecord:
        """Everything kept about the conversation, for the trace page."""
        ...

    def spend_of(self, conversation_ids: Sequence[int]) -> dict[int, LlmSpend]:
        """Conversations without a call are left out."""
        ...

    def readable_documents(self, scope: DocumentScope) -> frozenset[str]:
        """Codes of the documents this reader may open."""
        ...
