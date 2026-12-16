"""AgentRuntime: lock, secret filter, OTP waits, and recovery from a dying turn."""

import pytest
from graph_support import Counter, make_runtime, otp_tool, stored_messages, tool
from sqlalchemy import select

from helpdesk.agent import runtime as runtime_module
from helpdesk.agent.gateway import ToolGateway
from helpdesk.agent.llm.fake import text_reply, tool_call_reply
from helpdesk.agent.llm.provider import LLMError
from helpdesk.agent.runtime import APOLOGY, EMPTY_MESSAGE_REPLY
from helpdesk.agent.tools.registry import ToolOutcome
from helpdesk.core.db import LockTimeoutError, conversation_lock
from helpdesk.core.errors import DomainError
from helpdesk.models.itsm import Ticket


def tickets_of(owner_session) -> list[Ticket]:
    owner_session.expire_all()
    return list(owner_session.scalars(select(Ticket)))


def test_a_message_gets_a_reply_and_progress_events(rc, conversation, owner_session):
    runtime, _ = make_runtime(
        rc,
        [tool_call_reply(("echo", {})), text_reply("Xong.")],
        [tool("echo", Counter())],
    )
    seen: list[dict] = []

    result = runtime.send_message(conversation.id, "làm đi", on_event=seen.append)

    assert (result.reply, result.ui_action) == ("Xong.", None)
    assert [e["type"] for e in seen] == ["progress"]
    assert seen[0]["tool"] == "echo"
    assert result.events == tuple(seen)
    assert [m.role for m in stored_messages(owner_session, conversation)] == [
        "user",
        "assistant",
        "tool",
        "assistant",
    ]


def test_an_empty_message_never_reaches_the_model(rc, conversation):
    runtime, fake = make_runtime(rc, [], [])

    assert runtime.send_message(conversation.id, "   ").reply == EMPTY_MESSAGE_REPLY
    assert fake.calls == []


def test_an_unknown_conversation_is_refused(rc, conversation):
    runtime, _ = make_runtime(rc, [], [])

    with pytest.raises(DomainError) as raised:
        runtime.send_message(conversation.id + 999, "xin chào")

    assert raised.value.code == "conversation_not_found"


def test_a_password_typed_into_chat_never_reaches_the_model_or_the_database(
    rc, conversation, owner_session
):
    runtime, fake = make_runtime(rc, [text_reply("Đừng gửi mật khẩu qua chat nhé.")], [])

    runtime.send_message(conversation.id, "mật khẩu là Zx9Kq2Lm7Pw")

    sent_to_model = " ".join(m.content for m in fake.calls[0].messages)
    stored = " ".join(m.content for m in stored_messages(owner_session, conversation))
    assert "Zx9Kq2Lm7Pw" not in sent_to_model + stored
    assert "[đã ẩn]" in sent_to_model


def test_the_lock_is_held_for_the_whole_turn_and_released_after(rc, conversation):
    attempts: list[str] = []

    def try_to_take_the_lock(env, args):
        try:
            with conversation_lock(rc.engine, conversation.id, timeout=0.2):
                attempts.append("acquired")
        except LockTimeoutError:
            attempts.append("busy")
        return ToolOutcome("ok")

    runtime, _ = make_runtime(
        rc,
        [tool_call_reply(("probe", {})), text_reply("ok")],
        [tool("probe", Counter(), outcome=try_to_take_the_lock)],
    )

    runtime.send_message(conversation.id, "thử")

    assert attempts == ["busy"]
    with conversation_lock(rc.engine, conversation.id, timeout=0.2):
        pass


def test_the_lock_is_released_when_the_turn_blows_up(rc, conversation):
    def explode(messages, tools):
        raise RuntimeError("unexpected bug")

    runtime, _ = make_runtime(rc, [explode], [])

    with pytest.raises(RuntimeError, match="unexpected bug"):
        runtime.send_message(conversation.id, "a")

    with conversation_lock(rc.engine, conversation.id, timeout=0.2):
        pass


def test_a_turn_that_asks_for_the_otp_returns_no_reply_and_the_ui_action(rc, conversation):
    runtime, _ = make_runtime(
        rc, [tool_call_reply(("start_identity_verification", {}))], [otp_tool(Counter())]
    )

    result = runtime.send_message(conversation.id, "mở khóa giúp mình")

    assert (result.reply, result.ui_action) == (None, "otp_input")
    assert any(e.get("action") == "otp_input" for e in result.events)


def test_typing_a_message_instead_of_the_code_is_answered_in_the_same_turn(rc, conversation):
    runtime, fake = make_runtime(
        rc,
        [tool_call_reply(("start_identity_verification", {})), text_reply("Đang là buổi sáng.")],
        [otp_tool(Counter())],
    )
    runtime.send_message(conversation.id, "mở khóa giúp mình")

    result = runtime.send_message(conversation.id, "mà bây giờ là buổi nào?")

    assert (result.reply, result.ui_action) == ("Đang là buổi sáng.", None)
    assert len(fake.calls) == 2
    assert fake.calls[1].messages[-1].content == "mà bây giờ là buổi nào?"


def test_a_code_in_the_box_with_no_challenge_ends_the_wait(rc, conversation):
    runtime, fake = make_runtime(
        rc,
        [tool_call_reply(("start_identity_verification", {})), text_reply("Chưa xác minh được.")],
        [otp_tool(Counter())],
    )
    runtime.send_message(conversation.id, "mở khóa")

    result = runtime.submit_otp(conversation.id, "123456")

    assert result.reply == "Chưa xác minh được."
    assert "chưa được xác minh" in fake.calls[1].messages[-1].content


def test_a_code_with_nothing_pending_is_politely_refused(rc, conversation):
    runtime, fake = make_runtime(rc, [], [])

    result = runtime.submit_otp(conversation.id, "123456")

    assert result.ui_action is None
    assert "không có yêu cầu xác minh" in str(result.reply)
    assert fake.calls == []


def test_a_fatal_llm_error_gets_an_apology_a_ticket_and_a_usable_thread(
    rc, conversation, owner_session
):
    runtime, _ = make_runtime(
        rc,
        [
            tool_call_reply(("echo", {})),
            LLMError("HTTP 400", retryable=False, status_code=400),
            text_reply("Mình đây, hỏi tiếp đi."),
        ],
        [tool("echo", Counter())],
    )

    broken = runtime.send_message(conversation.id, "làm đi")
    later = runtime.send_message(conversation.id, "còn đó không?")

    assert broken.reply is not None
    assert broken.reply.startswith(APOLOGY)
    assert "ticket" in broken.reply
    assert len(tickets_of(owner_session)) == 1
    assert later.reply == "Mình đây, hỏi tiếp đi."


def test_an_assistant_message_with_open_tool_calls_is_closed_by_the_recovery(rc, conversation):
    runtime, fake = make_runtime(
        rc,
        [
            tool_call_reply(("echo", {}), ("echo", {}), id_prefix="a"),
            LLMError("HTTP 401", retryable=False, status_code=401),
            text_reply("tiếp"),
        ],
        [tool("echo", Counter())],
    )
    runtime.send_message(conversation.id, "a")

    runtime.send_message(conversation.id, "b")

    # FakeProvider rejects a history with an unanswered call, so reaching here proves closure.
    assert len(fake.calls) == 3


def test_a_dying_turn_while_waiting_for_the_otp_is_repaired(rc, conversation):
    runtime, _ = make_runtime(
        rc,
        [
            tool_call_reply(("start_identity_verification", {})),
            LLMError("HTTP 400", retryable=False, status_code=400),
            text_reply("ổn rồi"),
        ],
        [otp_tool(Counter())],
    )
    runtime.send_message(conversation.id, "mở khóa")

    failed = runtime.send_message(conversation.id, "mà này")
    later = runtime.send_message(conversation.id, "sao rồi")

    assert failed.reply is not None
    assert failed.reply.startswith(APOLOGY)
    assert (later.reply, later.ui_action) == ("ổn rồi", None)


def test_retries_that_all_fail_are_handled_like_any_fatal_error(rc, conversation):
    runtime, fake = make_runtime(
        rc,
        [LLMError("HTTP 503", retryable=True, status_code=503)] * 3 + [text_reply("lại ổn")],
        [],
    )

    broken = runtime.send_message(conversation.id, "a")
    later = runtime.send_message(conversation.id, "b")

    assert broken.reply is not None
    assert broken.reply.startswith(APOLOGY)
    assert later.reply == "lại ổn"
    assert len(fake.calls) == 4


def test_a_spent_daily_budget_ends_the_turn_politely_without_calling_the_model(
    rc, conversation, owner_session
):
    runtime, fake = make_runtime(rc, [text_reply("không bao giờ")], [], budget_usd=0)

    result = runtime.send_message(conversation.id, "a")

    assert result.reply is not None
    assert result.reply.startswith(APOLOGY)
    assert fake.calls == []
    assert len(tickets_of(owner_session)) == 1


def test_a_runaway_turn_is_stopped_by_the_recursion_limit_and_repaired(
    rc, conversation, monkeypatch
):
    looping = [True]

    def loop_or_answer(messages, tools):
        return tool_call_reply(("echo", {})) if looping[0] else text_reply("hết")

    monkeypatch.setattr(runtime_module, "GRAPH_RECURSION_LIMIT", 6)
    runtime, _ = make_runtime(rc, [loop_or_answer] * 10, [tool("echo", Counter())])

    stopped = runtime.send_message(conversation.id, "cứ lặp")
    looping[0] = False
    later = runtime.send_message(conversation.id, "còn đó không")

    assert stopped.reply is not None
    assert stopped.reply.startswith(APOLOGY)
    assert later.reply == "hết"


def test_a_turn_killed_between_tool_and_checkpoint_does_not_block_the_next_one(
    rc, conversation, monkeypatch
):
    counter = Counter()
    runtime, fake = make_runtime(
        rc,
        [tool_call_reply(("write", {"text": "x"})), text_reply("Việc trước đã xong.")],
        [tool("write", counter, access="write")],
    )
    real = ToolGateway.execute_batch

    def die_after_running(self, *args, **kwargs):
        real(self, *args, **kwargs)
        raise RuntimeError("process died after the write")

    with monkeypatch.context() as patched:
        patched.setattr(ToolGateway, "execute_batch", die_after_running)
        with pytest.raises(RuntimeError, match="process died"):
            runtime.send_message(conversation.id, "ghi đi")

    result = runtime.send_message(conversation.id, "xong chưa?")

    assert result.reply == "Việc trước đã xong."
    assert counter.count("write") == 1
    answer = next(m for m in fake.calls[1].messages if m.role == "tool")
    assert '"echo": "x"' in answer.content  # what really happened, not "skipped"
