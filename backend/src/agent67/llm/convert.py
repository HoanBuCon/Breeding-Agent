"""Lossless conversion between LangGraph state messages and ``ChatMessage`` (ADR-004, ADR-017).

Only ``langchain_core.messages`` types are used (ADR-016). Two problems are solved here:

* ``ChatMessage`` keeps tool-call arguments as the model's raw JSON text, while
  ``AIMessage.tool_calls`` wants a dict. Text that is not a JSON object goes to
  ``invalid_tool_calls`` so it never crashes and still reaches the API with the same id.
* ``AIMessage`` keeps valid and invalid calls in two lists, which loses their interleaving, so
  the original order of ids is kept in ``additional_kwargs``.
"""

import json
from collections.abc import Sequence
from typing import Any

from langchain_core.messages import (
    AIMessage,
    AnyMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)

from agent67.llm.provider import ChatMessage
from helpdesk.contract.tools import ToolCall

ORDER_KEY = "tool_call_order"
RAW_ARGS_KEY = "raw_tool_arguments"
REASONING_KEY = "reasoning_content"


def _text(content: str | list[str | dict[str, Any]]) -> str:
    if isinstance(content, str):
        return content
    parts: list[str] = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif block.get("type") == "text":
            parts.append(str(block.get("text", "")))
    return "".join(parts)


def _parse_object(raw: str) -> tuple[dict[str, Any] | None, str | None]:
    """Return (args, None) for a JSON object, else (None, reason)."""
    try:
        value = json.loads(raw)
    except ValueError as exc:
        return None, f"arguments are not valid JSON: {exc}"
    if not isinstance(value, dict):
        return None, "arguments must be a JSON object"
    return value, None


def from_chat_message(message: ChatMessage) -> AnyMessage:
    """Convert one ``ChatMessage`` (e.g. a model reply) to a LangGraph state message."""
    if message.role == "system":
        return SystemMessage(message.content)
    if message.role == "user":
        return HumanMessage(message.content)
    if message.role == "tool":
        return ToolMessage(message.content, tool_call_id=message.tool_call_id or "")

    valid: list[Any] = []
    invalid: list[Any] = []
    raw_args: dict[str, str] = {}
    for call in message.tool_calls:
        raw_args[call.id] = call.arguments
        args, error = _parse_object(call.arguments)
        if args is None:
            invalid.append(
                {
                    "name": call.name,
                    "args": call.arguments,
                    "id": call.id,
                    "error": error,
                    "type": "invalid_tool_call",
                }
            )
        else:
            valid.append({"name": call.name, "args": args, "id": call.id, "type": "tool_call"})
    extra: dict[str, Any] = {}
    if message.tool_calls:
        extra[ORDER_KEY] = [c.id for c in message.tool_calls]
        extra[RAW_ARGS_KEY] = raw_args
    if message.reasoning_content is not None:
        extra[REASONING_KEY] = message.reasoning_content
    return AIMessage(
        content=message.content,
        tool_calls=valid,
        invalid_tool_calls=invalid,
        additional_kwargs=extra,
    )


def _assistant_calls(message: AIMessage) -> tuple[ToolCall, ...]:
    raw_args: dict[str, str] = message.additional_kwargs.get(RAW_ARGS_KEY, {})
    calls: list[ToolCall] = []
    for call in message.tool_calls:
        cid = call["id"] or ""
        cached = raw_args.get(cid)
        # The cached raw text is only reused while it still means the same thing as the dict.
        if cached is not None and _parse_object(cached)[0] == call["args"]:
            text = cached
        else:
            text = json.dumps(call["args"], ensure_ascii=False)
        calls.append(ToolCall(cid, call["name"], text))
    calls.extend(
        ToolCall(bad["id"] or "", bad["name"] or "", bad["args"] or "")
        for bad in message.invalid_tool_calls
    )
    order: list[str] = message.additional_kwargs.get(ORDER_KEY, [])
    if order:
        position = {cid: i for i, cid in enumerate(order)}
        calls.sort(key=lambda c: position.get(c.id, len(position)))  # stable for unknown ids
    return tuple(calls)


def to_chat_message(message: BaseMessage) -> ChatMessage:
    content = _text(message.content)
    if isinstance(message, SystemMessage):
        return ChatMessage("system", content)
    if isinstance(message, HumanMessage):
        return ChatMessage("user", content)
    if isinstance(message, ToolMessage):
        return ChatMessage("tool", content, tool_call_id=message.tool_call_id)
    if isinstance(message, AIMessage):
        return ChatMessage(
            "assistant",
            content,
            tool_calls=_assistant_calls(message),
            reasoning_content=message.additional_kwargs.get(REASONING_KEY),
        )
    raise TypeError(f"unsupported message type: {type(message).__name__}")


def to_chat_messages(messages: Sequence[BaseMessage]) -> list[ChatMessage]:
    return [to_chat_message(m) for m in messages]


def missing_chat_tool_results(messages: Sequence[ChatMessage]) -> list[ToolCall]:
    """Tool calls with no tool message between their assistant message and the next non-tool one.

    The Chat Completions API rejects such histories (ADR-017 item 3).
    """
    missing: list[ToolCall] = []
    for i, message in enumerate(messages):
        if message.role != "assistant" or not message.tool_calls:
            continue
        answered: set[str | None] = set()
        for follower in messages[i + 1 :]:
            if follower.role != "tool":
                break
            answered.add(follower.tool_call_id)
        missing.extend(c for c in message.tool_calls if c.id not in answered)
    return missing


def missing_tool_results(messages: Sequence[BaseMessage]) -> list[ToolCall]:
    return missing_chat_tool_results(to_chat_messages(messages))
