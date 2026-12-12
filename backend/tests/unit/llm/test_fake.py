import pytest

from helpdesk.agent.llm.fake import (
    FakeProvider,
    HistoryRejected,
    text_reply,
    tool_call_reply,
)
from helpdesk.agent.llm.provider import ChatMessage, ChatOptions, LLMError, ToolSchema

USER = ChatMessage("user", "hi")


def test_plays_script_in_order_and_records_requests() -> None:
    fake = FakeProvider([text_reply("a"), text_reply("b")])
    tool = ToolSchema("t", "d", {"type": "object"})
    assert fake.complete([USER], [tool], ChatOptions(temperature=0.3)).message.content == "a"
    assert fake.complete([USER]).message.content == "b"
    assert fake.calls[0].tools == (tool,)
    assert fake.calls[0].options.temperature == 0.3
    assert fake.calls[1].options == ChatOptions()
    fake.assert_exhausted()


def test_error_and_callable_steps() -> None:
    boom = LLMError("boom", retryable=True, status_code=503)
    fake = FakeProvider([boom, lambda msgs, _tools: text_reply(f"n={len(msgs)}")])
    with pytest.raises(LLMError) as info:
        fake.complete([USER])
    assert info.value.retryable
    assert fake.complete([USER, USER]).message.content == "n=2"


def test_exhausted_script_raises_clear_assertion() -> None:
    with pytest.raises(AssertionError, match="script exhausted"):
        FakeProvider().complete([USER])


def test_unused_steps_are_reported() -> None:
    with pytest.raises(AssertionError, match="never used"):
        FakeProvider([text_reply("x")]).assert_exhausted()


def test_tool_call_reply_has_deterministic_ids_and_raw_args() -> None:
    reply = tool_call_reply(("a", {"x": 1}), ("b", "{bad"), id_prefix="t1")
    calls = reply.message.tool_calls
    assert [c.id for c in calls] == ["t1_1", "t1_2"]
    assert calls[0].arguments == '{"x": 1}'
    assert calls[1].arguments == "{bad"
    assert reply.finish_reason == "tool_calls"


def test_rejects_history_with_missing_tool_result() -> None:
    reply = tool_call_reply(("a", {}), ("b", {}))
    history = [USER, reply.message, ChatMessage("tool", "ok", tool_call_id="call_1")]
    fake = FakeProvider([text_reply("x")])
    with pytest.raises(HistoryRejected, match="call_2"):
        fake.complete(history)


def test_rejects_orphan_tool_message_and_accepts_complete_history() -> None:
    fake = FakeProvider([text_reply("x"), text_reply("y")])
    with pytest.raises(HistoryRejected, match="answers no tool call"):
        fake.complete([USER, ChatMessage("tool", "ok", tool_call_id="zzz")])
    reply = tool_call_reply(("a", {}))
    done = [USER, reply.message, ChatMessage("tool", "ok", tool_call_id="call_1")]
    assert fake.complete(done).message.content == "x"


def test_validation_can_be_disabled() -> None:
    reply = tool_call_reply(("a", {}))
    fake = FakeProvider([text_reply("x")], validate_history=False)
    assert fake.complete([USER, reply.message]).message.content == "x"
