"""What Agent 67 may ask of Core during a turn."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from helpdesk.contract.tools import (
    BatchResult,
    LookupNeeded,
    Lookups,
    ToolCall,
    ToolInfo,
    ToolResult,
)


@dataclass(frozen=True, slots=True)
class OutboxEvent:
    """Something that happened outside the conversation, as the model may see it."""

    id: int
    kind: str
    payload: dict[str, Any]


@dataclass(frozen=True, slots=True)
class TurnStart:
    text: str | None  # the user's message, checked for secrets once more
    logged_in: bool  # never who
    events: tuple[OutboxEvent, ...] = ()


@dataclass(frozen=True, slots=True)
class AskedCall:
    """A tool call together with the assistant message (Agent 67's row id) that made it."""

    message_id: int
    call: ToolCall


class CoreClient(Protocol):
    """``token`` is the turn token of ``Turn``: Core takes the conversation and the identity from
    it and from nothing else (FR-SVC-03). A token that is forged, expired or whose turn is over
    raises ``TurnRejectedError``; Core out of reach raises ``ServiceUnavailableError``."""

    def catalogue(self) -> tuple[ToolInfo, ...]:
        """The tools, in the order the model sees them. Needs no turn."""
        ...

    def begin(self, token: str, text: str | None) -> TurnStart:
        """Read only: the events stay undelivered until ``acknowledge``."""
        ...

    def acknowledge(self, token: str, event_ids: Sequence[int]) -> None:
        """The events are stored in the history; they are not given again."""
        ...

    def execute_batch(
        self,
        token: str,
        message_id: int,
        calls: Sequence[ToolCall],
        *,
        writes_left: int,
        doc_calls_left: int,
        lookups: Lookups | None = None,
    ) -> BatchResult | LookupNeeded:
        """The calls of one assistant message, in order."""
        ...

    def recorded_results(self, token: str, asked: Sequence[AskedCall]) -> list[ToolResult | None]:
        """One entry per call: its result when it already ran, else None."""
        ...

    def escalate(self, token: str, reason: str) -> str | None:
        """Open or find the handoff ticket and return its number, None when Core declines.
        ``reason`` is one of the codes in ``contract.handoff``."""
        ...

    def release_answer(self, token: str, text: str, rejected_refs: Sequence[str]) -> str:
        """The answer without anything like a password. Citations that Agent 67 had to remove
        (BR-20) are audited."""
        ...
