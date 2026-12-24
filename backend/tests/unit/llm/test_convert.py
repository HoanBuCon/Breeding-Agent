from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agent67.llm.convert import (
    from_chat_message,
    missing_chat_tool_results,
    missing_tool_results,
    to_chat_messages,
)
from agent67.llm.provider import ChatMessage
from helpdesk.contract.tools import ToolCall


def test_valid_tool_call_becomes_dict_args_and_round_trips_raw_text() -> None:
    raw = '{"a":  1,  "b": "x"}'  # odd spacing must survive
    chat = ChatMessage("assistant", "", (ToolCall("c1", "lookup", raw),))
    ai = from_chat_message(chat)
    assert isinstance(ai, AIMessage)
    assert ai.tool_calls[0]["args"] == {"a": 1, "b": "x"}
    assert ai.invalid_tool_calls == []
    assert to_chat_messages([ai]) == [chat]


def test_malformed_json_is_kept_as_invalid_call_with_same_id() -> None:
    chat = ChatMessage("assistant", "", (ToolCall("c9", "lookup", '{"a": '),))
    ai = from_chat_message(chat)
    assert isinstance(ai, AIMessage)
    assert ai.tool_calls == []
    assert ai.invalid_tool_calls[0]["id"] == "c9"
    assert ai.invalid_tool_calls[0]["error"]
    assert to_chat_messages([ai]) == [chat]


def test_non_object_and_empty_arguments_are_invalid() -> None:
    calls = (ToolCall("a", "t", "[1]"), ToolCall("b", "t", ""), ToolCall("c", "t", "{}"))
    ai = from_chat_message(ChatMessage("assistant", "", calls))
    assert isinstance(ai, AIMessage)
    assert [c["id"] for c in ai.invalid_tool_calls] == ["a", "b"]
    assert [c["id"] for c in ai.tool_calls] == ["c"]
    assert to_chat_messages([ai])[0].tool_calls == calls


def test_reasoning_content_round_trips_via_additional_kwargs() -> None:
    chat = ChatMessage("assistant", "answer", reasoning_content="because")
    ai = from_chat_message(chat)
    assert isinstance(ai, AIMessage)
    assert ai.additional_kwargs["reasoning_content"] == "because"
    assert to_chat_messages([ai]) == [chat]


def test_missing_tool_results_reports_unanswered_calls() -> None:
    ai = from_chat_message(
        ChatMessage("assistant", "", (ToolCall("a", "t", "{}"), ToolCall("b", "t", "{")))
    )
    assert isinstance(ai, AIMessage)
    msgs = [HumanMessage("q"), ai, ToolMessage("ok", tool_call_id="a")]
    assert [c.id for c in missing_tool_results(msgs)] == ["b"]
    msgs.append(ToolMessage("ok", tool_call_id="b"))
    assert missing_tool_results(msgs) == []


def test_tool_result_after_a_later_non_tool_message_does_not_count() -> None:
    chat = [
        ChatMessage("assistant", "", (ToolCall("a", "t", "{}"),)),
        ChatMessage("user", "hello"),
        ChatMessage("tool", "late", tool_call_id="a"),
    ]
    assert [c.id for c in missing_chat_tool_results(chat)] == ["a"]
