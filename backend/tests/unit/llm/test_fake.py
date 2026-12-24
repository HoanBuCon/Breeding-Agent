import pytest

from helpdesk.agent.llm.fake import (
    FakeProvider,
    HistoryRejected,
    text_reply,
    tool_call_reply,
)
from helpdesk.agent.llm.provider import ChatMessage

USER = ChatMessage("user", "hi")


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
