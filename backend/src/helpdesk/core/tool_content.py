"""The shape of what a tool call answers, as the model reads it and the trace stores it."""

import re
from collections.abc import Sequence
from typing import Any

MAX_TOOL_NAME_CHARS = 64
_UNSAFE_NAME_CHARS = re.compile(r"[^A-Za-z0-9_.-]")


def safe_tool_name(name: str) -> str:
    """The model chooses tool names, so what is stored and returned is short and inert."""
    return _UNSAFE_NAME_CHARS.sub("?", name)[:MAX_TOOL_NAME_CHARS]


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
