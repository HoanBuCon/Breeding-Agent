"""Tools as the two services exchange them."""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

Access = Literal["read", "write", "meta"]

OTP_INPUT = "otp_input"


@dataclass(frozen=True, slots=True)
class ToolCall:
    id: str
    name: str
    arguments: str  # raw JSON text from the model; the gateway validates it


@dataclass(frozen=True, slots=True)
class ToolSchema:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema


@dataclass(frozen=True, slots=True)
class ToolInfo:
    """One entry of the catalogue. The order of the catalogue is part of the cached prompt."""

    schema: ToolSchema
    access: Access
    retrieves_documents: bool = False


@dataclass(frozen=True, slots=True)
class ToolResult:
    """``content`` is exactly what goes to the LLM as the tool message."""

    tool_call_id: str  # the model's own id, for the ToolMessage
    tool_name: str
    content: dict[str, Any]  # {"status", "data", "policy": {"rule_ids", "hint"}}
    ui_action: str | None = None
    prompt_tokens: int = 0  # LLM input spent inside the tool; 0 for a replayed result

    @property
    def status(self) -> str:
        return str(self.content["status"])

    @property
    def text(self) -> str:
        return json.dumps(self.content, ensure_ascii=False)


@dataclass(frozen=True, slots=True)
class BatchResult:
    results: tuple[ToolResult, ...]  # one per call, in call order
    writes_used: int  # write calls run and not refused; replays and failures count too
    ui_action: str | None  # first ui_action requested by a result, for example "otp_input"
    doc_calls_used: int = 0  # document lookups that ran
    prompt_tokens: int = 0  # sum over the results


@dataclass(frozen=True, slots=True)
class LookupNeeded:
    """The gateway has checked this document lookup and Agent 67 must run it. ``arguments`` are
    the validated ones. The batch is then sent again with the outcome: the calls before it return
    their stored results (idempotency layer 1), so nothing is done twice."""

    call_id: str
    arguments: dict[str, Any]


@dataclass(frozen=True, slots=True)
class LookupSearch:
    """One query a lookup sent to retrieval, for the trace: passage refs, never their text."""

    idea: int
    round: int  # 0 is the first search of an idea
    query: str
    retrieval_mode: str  # the one that really ran
    refs: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class LookupOutcome:
    """What a lookup found. ``status`` is None when it failed unexpectedly: the gateway records
    the error and the model gets the generic answer."""

    status: str | None
    data: dict[str, Any] = field(default_factory=dict)
    trace: dict[str, Any] = field(default_factory=dict)  # recorded, never shown to the model
    prompt_tokens: int = 0
    latency_ms: int = 0
    searches: tuple[LookupSearch, ...] = ()  # recorded under the call, never shown to the model


Lookups = Mapping[str, LookupOutcome]  # by ``ToolCall.id``
