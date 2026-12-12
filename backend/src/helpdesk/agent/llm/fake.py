"""Scripted ``ChatProvider`` for tests: no network, records every request (ADR-004)."""

import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from helpdesk.agent.llm.convert import missing_chat_tool_results
from helpdesk.agent.llm.provider import (
    ChatMessage,
    ChatOptions,
    ChatResult,
    LLMError,
    ToolCall,
    ToolSchema,
    Usage,
)

Step = ChatResult | LLMError | Callable[[Sequence[ChatMessage], Sequence[ToolSchema]], ChatResult]

FAKE_MODEL = "fake-model"


class HistoryRejected(AssertionError):
    """The history would be rejected by the real API.

    An AssertionError, not an LLMError, so that graph error handling cannot hide the bug.
    """


@dataclass(frozen=True, slots=True)
class RecordedRequest:
    messages: tuple[ChatMessage, ...]
    tools: tuple[ToolSchema, ...]
    options: ChatOptions


def text_reply(
    text: str, *, usage: Usage | None = None, finish_reason: str = "stop", model: str = FAKE_MODEL
) -> ChatResult:
    return ChatResult(
        ChatMessage("assistant", text), model, usage or Usage(), finish_reason, latency_ms=1
    )


def tool_call(name: str, arguments: Mapping[str, Any] | str, call_id: str) -> ToolCall:
    """``arguments`` may be a dict (serialised) or raw text, e.g. malformed JSON."""
    raw = arguments if isinstance(arguments, str) else json.dumps(arguments, ensure_ascii=False)
    return ToolCall(call_id, name, raw)


def tool_call_reply(
    *calls: tuple[str, Mapping[str, Any] | str],
    text: str = "",
    id_prefix: str = "call",
    usage: Usage | None = None,
    reasoning_content: str | None = None,
) -> ChatResult:
    """A reply requesting tools; ids are ``<id_prefix>_1``, ``_2``...

    Use a different ``id_prefix`` per reply in one script, or ids collide.
    """
    tool_calls = tuple(
        tool_call(name, args, f"{id_prefix}_{i}") for i, (name, args) in enumerate(calls, 1)
    )
    message = ChatMessage("assistant", text, tool_calls, reasoning_content=reasoning_content)
    return ChatResult(message, FAKE_MODEL, usage or Usage(), "tool_calls", latency_ms=1)


class FakeProvider:
    def __init__(self, script: Iterable[Step] = (), *, validate_history: bool = True) -> None:
        self._script = list(script)
        self._next = 0
        self._validate = validate_history
        self.calls: list[RecordedRequest] = []

    @property
    def remaining(self) -> int:
        return len(self._script) - self._next

    def assert_exhausted(self) -> None:
        if self.remaining:
            raise AssertionError(f"{self.remaining} scripted reply(ies) were never used")

    def complete(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSchema] = (),
        options: ChatOptions | None = None,
    ) -> ChatResult:
        self.calls.append(RecordedRequest(tuple(messages), tuple(tools), options or ChatOptions()))
        if self._validate:
            self._check_history(messages)
        if self._next >= len(self._script):
            raise AssertionError(
                f"FakeProvider script exhausted: call #{len(self.calls)} but only "
                f"{len(self._script)} step(s) were scripted"
            )
        step = self._script[self._next]
        self._next += 1
        if isinstance(step, LLMError):
            raise step
        if isinstance(step, ChatResult):
            return step
        return step(messages, tools)

    @staticmethod
    def _check_history(messages: Sequence[ChatMessage]) -> None:
        missing = missing_chat_tool_results(messages)
        if missing:
            ids = ", ".join(c.id for c in missing)
            raise HistoryRejected(
                f"tool calls without a tool result before the next message: {ids}"
            )
        answerable: set[str] = set()
        for m in messages:
            if m.role == "assistant":
                answerable = {c.id for c in m.tool_calls}
            elif m.role == "tool":
                if m.tool_call_id not in answerable:
                    raise HistoryRejected(f"tool message {m.tool_call_id!r} answers no tool call")
            else:
                answerable = set()
