from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from helpdesk.agent.llm.convert import (
    from_chat_message,
    missing_chat_tool_results,
    missing_tool_results,
    to_chat_messages,
)
from helpdesk.agent.llm.provider import ChatMessage, ToolCall


def test_plain_roles_convert() -> None:
    out = to_chat_messages(
        [
            SystemMessage("sys"),
            HumanMessage("hi"),
            AIMessage("hello"),
            ToolMessage("r", tool_call_id="c1"),
        ]
    )
    assert out == [
        ChatMessage("system", "sys"),
        ChatMessage("user", "hi"),
        ChatMessage("assistant", "hello"),
        ChatMessage("tool", "r", tool_call_id="c1"),
    ]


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


def test_mixed_valid_and_invalid_calls_keep_order() -> None:
    calls = (
        ToolCall("1", "t", '{"x": 1}'),
        ToolCall("2", "t", "{oops"),
        ToolCall("3", "t", '{"y": 2}'),
        ToolCall("4", "t", "nope"),
    )
    chat = ChatMessage("assistant", "txt", calls)
    assert to_chat_messages([from_chat_message(chat)]) == [chat]


def test_order_falls_back_to_valid_then_invalid_without_order_hint() -> None:
    ai = AIMessage(
        "",
        tool_calls=[{"name": "t", "args": {"k": 1}, "id": "v", "type": "tool_call"}],
        invalid_tool_calls=[
            {"name": "t", "args": "{", "id": "i", "error": "bad", "type": "invalid_tool_call"}
        ],
    )
    out = to_chat_messages([ai])[0]
    assert [c.id for c in out.tool_calls] == ["v", "i"]
    assert out.tool_calls[0].arguments == '{"k": 1}'


def test_edited_args_win_over_cached_raw_text() -> None:
    ai = from_chat_message(ChatMessage("assistant", "", (ToolCall("c", "t", '{"a":1}'),)))
    assert isinstance(ai, AIMessage)
    ai.tool_calls[0]["args"]["a"] = 2
    assert to_chat_messages([ai])[0].tool_calls[0].arguments == '{"a": 2}'


def test_reasoning_content_round_trips_via_additional_kwargs() -> None:
    chat = ChatMessage("assistant", "answer", reasoning_content="because")
    ai = from_chat_message(chat)
    assert isinstance(ai, AIMessage)
    assert ai.additional_kwargs["reasoning_content"] == "because"
    assert to_chat_messages([ai]) == [chat]


def test_unicode_content_and_text_blocks() -> None:
    ai = AIMessage(content=[{"type": "text", "text": "Xin "}, {"type": "text", "text": "chào"}])
    assert to_chat_messages([ai])[0].content == "Xin chào"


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


def test_missing_tool_results_checks_every_assistant_message() -> None:
    chat = [
        ChatMessage("assistant", "", (ToolCall("a", "t", "{}"),)),
        ChatMessage("assistant", "", (ToolCall("b", "t", "{}"),)),
        ChatMessage("tool", "r", tool_call_id="b"),
    ]
    assert [c.id for c in missing_chat_tool_results(chat)] == ["a"]
