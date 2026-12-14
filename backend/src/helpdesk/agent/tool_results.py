"""What the gateway hands back to the graph: one ``ToolResult`` per tool call."""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from helpdesk.agent.llm.provider import ToolCall

MAX_TOOL_NAME_CHARS = 64
_UNSAFE_NAME_CHARS = re.compile(r"[^A-Za-z0-9_.-]")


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
    writes_used: int  # executed write calls; replays and failures count too
    ui_action: str | None  # first ui_action requested by a result, for example "otp_input"
    doc_calls_used: int = 0  # consult_documents calls that ran
    prompt_tokens: int = 0  # sum over the results


def result_content(
    status: str,
    data: dict[str, Any] | None = None,
    rule_ids: Sequence[str] = (),
    hint: str = "",
) -> dict[str, Any]:
    return {
        "status": status,
        "data": data or {},
        "policy": {"rule_ids": list(rule_ids), "hint": hint},
    }


def safe_tool_name(name: str) -> str:
    """The model chooses tool names, so what is stored and returned is short and inert."""
    return _UNSAFE_NAME_CHARS.sub("?", name)[:MAX_TOOL_NAME_CHARS]


def skipped_result(call: ToolCall, reason: str) -> ToolResult:
    return ToolResult(
        call.id, safe_tool_name(call.name), result_content("skipped", {"reason": reason})
    )


def error_result(call_id: str, tool_name: str, code: str, message: str) -> ToolResult:
    return ToolResult(
        call_id, tool_name, result_content("error", {"code": code, "message": message})
    )
