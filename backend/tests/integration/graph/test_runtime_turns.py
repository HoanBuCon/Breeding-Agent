"""A chat turn end to end: lock, secret filter, OTP waits, and recovery from a dying turn."""

import uuid
from dataclasses import replace

import pytest
from company_rows import add_conversation
from graph_support import Counter, make_chat, otp_tool, stored_messages, tool
from sqlalchemy import select

from agent67 import runtime as runtime_module
from agent67.llm.fake import text_reply, tool_call_reply
from agent67.llm.provider import LLMError, Usage
from agent67.runtime import APOLOGY, CONVERSATION_FULL_WITH_TICKET
from helpdesk.contract.enums import MessageRole
from helpdesk.core.db import LockTimeoutError, conversation_lock
from helpdesk.gateway.core_client import InProcessCoreClient
from helpdesk.gateway.gateway import ToolGateway
from helpdesk.gateway.tools.registry import ToolOutcome
from helpdesk.models.enums import ConversationEventKind
from helpdesk.models.itsm import Ticket
from helpdesk.services.conversation import events


def tickets_of(owner_session) -> list[Ticket]:
    owner_session.expire_all()
    return list(owner_session.scalars(select(Ticket)))


def test_a_message_gets_a_reply_and_progress_events(rc, conversation, owner_session):
    chat, _ = make_chat(
        rc,
        [tool_call_reply(("echo", {})), text_reply("Xong.")],
        [tool("echo", Counter())],
    )
    seen: list[dict] = []

    result = chat.send_message(conversation.id, "làm đi", on_event=seen.append)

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


def test_a_password_typed_into_chat_never_reaches_the_model_or_the_database(
    rc, conversation, owner_session
):
    chat, fake = make_chat(rc, [text_reply("Đừng gửi mật khẩu qua chat nhé.")], [])

    chat.send_message(conversation.id, "mật khẩu là Zx9Kq2Lm7Pw")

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

    chat, _ = make_chat(
        rc,
        [tool_call_reply(("probe", {})), text_reply("ok")],
        [tool("probe", Counter(), outcome=try_to_take_the_lock)],
    )

    chat.send_message(conversation.id, "thử")

    assert attempts == ["busy"]
    with conversation_lock(rc.engine, conversation.id, timeout=0.2):
        pass


def test_the_lock_is_released_when_the_turn_blows_up(rc, conversation):
    def explode(messages, tools):
        raise RuntimeError("unexpected bug")

    chat, _ = make_chat(rc, [explode], [])

    with pytest.raises(RuntimeError, match="unexpected bug"):
        chat.send_message(conversation.id, "a")

    with conversation_lock(rc.engine, conversation.id, timeout=0.2):
        pass


def test_a_fatal_llm_error_gets_an_apology_a_ticket_and_a_usable_thread(
    rc, conversation, owner_session
):
    chat, _ = make_chat(
        rc,
        [
            tool_call_reply(("echo", {})),
            LLMError("HTTP 400", retryable=False, status_code=400),
            text_reply("Mình đây, hỏi tiếp đi."),
        ],
        [tool("echo", Counter())],
    )

    broken = chat.send_message(conversation.id, "làm đi")
    later = chat.send_message(conversation.id, "còn đó không?")

    assert broken.reply is not None
    assert broken.reply.startswith(APOLOGY)
    assert "ticket" in broken.reply
    assert len(tickets_of(owner_session)) == 1
    assert later.reply == "Mình đây, hỏi tiếp đi."


def test_an_assistant_message_with_open_tool_calls_is_closed_by_the_recovery(rc, conversation):
    chat, fake = make_chat(
        rc,
        [
            tool_call_reply(("echo", {}), ("echo", {}), id_prefix="a"),
            LLMError("HTTP 401", retryable=False, status_code=401),
            text_reply("tiếp"),
        ],
        [tool("echo", Counter())],
    )
    chat.send_message(conversation.id, "a")

    chat.send_message(conversation.id, "b")

    # FakeProvider rejects a history with an unanswered call, so reaching here proves closure.
    assert len(fake.calls) == 3


def test_a_dying_turn_while_waiting_for_the_otp_is_repaired(rc, conversation):
    chat, _ = make_chat(
        rc,
        [
            tool_call_reply(("start_identity_verification", {})),
            LLMError("HTTP 400", retryable=False, status_code=400),
            text_reply("ổn rồi"),
        ],
        [otp_tool(Counter())],
    )
    chat.send_message(conversation.id, "mở khóa")

    failed = chat.send_message(conversation.id, "mà này")
    later = chat.send_message(conversation.id, "sao rồi")

    assert failed.reply is not None
    assert failed.reply.startswith(APOLOGY)
    assert (later.reply, later.ui_action) == ("ổn rồi", None)


def test_a_spent_daily_budget_ends_the_turn_politely_without_calling_the_model(
    rc, conversation, owner_session
):
    chat, fake = make_chat(rc, [text_reply("không bao giờ")], [], budget_usd=0)

    result = chat.send_message(conversation.id, "a")

    assert result.reply is not None
    assert result.reply.startswith(APOLOGY)
    assert fake.calls == []
    assert len(tickets_of(owner_session)) == 1


def with_token_budget(rc, tokens: int):
    settings = rc.settings.model_copy(update={"llm_conversation_token_budget": tokens})
    return replace(rc, settings=settings)


def test_a_conversation_over_its_token_budget_is_handed_over_without_calling_the_model(
    rc, conversation, owner_session, world
):
    spent = Usage(prompt_tokens=80)
    chat, fake = make_chat(
        with_token_budget(rc, 100),
        [
            tool_call_reply(("echo", {}), usage=spent),
            text_reply("xong", usage=spent),
            text_reply("hội thoại khác"),
        ],
        [tool("echo", Counter())],
    )
    other = add_conversation(owner_session, uuid.uuid4().hex)

    # The budget runs out in the middle of this turn, which is left to finish.
    first = chat.send_message(conversation.id, "một")
    refused = chat.send_message(conversation.id, "hai")
    again = chat.send_message(conversation.id, "ba")
    elsewhere = chat.send_message(other.id, "xin chào")

    assert first.reply == "xong"
    (ticket,) = tickets_of(owner_session)
    expected = CONVERSATION_FULL_WITH_TICKET.format(ticket_number=ticket.number)
    assert refused.reply == again.reply == expected
    assert elsewhere.reply == "hội thoại khác"
    assert len(fake.calls) == 3
    assert [m.content for m in stored_messages(owner_session, conversation)][-2:] == [
        "ba",
        expected,
    ]


def test_a_runaway_turn_is_stopped_by_the_recursion_limit_and_repaired(
    rc, conversation, monkeypatch
):
    looping = [True]

    def loop_or_answer(messages, tools):
        return tool_call_reply(("echo", {})) if looping[0] else text_reply("hết")

    monkeypatch.setattr(runtime_module, "GRAPH_RECURSION_LIMIT", 6)
    chat, _ = make_chat(rc, [loop_or_answer] * 10, [tool("echo", Counter())])

    stopped = chat.send_message(conversation.id, "cứ lặp")
    looping[0] = False
    later = chat.send_message(conversation.id, "còn đó không")

    assert stopped.reply is not None
    assert stopped.reply.startswith(APOLOGY)
    assert later.reply == "hết"


def test_a_turn_killed_between_tool_and_checkpoint_does_not_block_the_next_one(
    rc, conversation, monkeypatch
):
    counter = Counter()
    chat, fake = make_chat(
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
            chat.send_message(conversation.id, "ghi đi")

    result = chat.send_message(conversation.id, "xong chưa?")

    assert result.reply == "Việc trước đã xong."
    assert counter.count("write") == 1
    answer = next(m for m in fake.calls[1].messages if m.role == "tool")
    assert '"echo": "x"' in answer.content  # what really happened, not "skipped"


def test_typing_a_message_instead_of_the_code_is_answered_in_the_same_turn(rc, conversation):
    chat, fake = make_chat(
        rc,
        [tool_call_reply(("start_identity_verification", {})), text_reply("Đang là buổi sáng.")],
        [otp_tool(Counter())],
    )
    chat.send_message(conversation.id, "mở khóa giúp mình")

    result = chat.send_message(conversation.id, "mà bây giờ là buổi nào?")

    assert (result.reply, result.ui_action) == ("Đang là buổi sáng.", None)
    assert len(fake.calls) == 2
    assert fake.calls[1].messages[-1].content == "mà bây giờ là buổi nào?"


def test_an_event_is_told_again_when_the_turn_dies_before_acknowledging_it(
    rc, conversation, owner_session, monkeypatch
):
    with rc.session_factory() as session:
        events.publish(
            session, rc.clock, conversation.id, ConversationEventKind.APPROVAL_DECIDED, {"n": 1}
        )
        session.commit()
    chat, fake = make_chat(rc, [text_reply("Yêu cầu đã được duyệt.")], [])

    def die(*_args: object) -> None:
        raise RuntimeError("process died before acknowledging")

    with monkeypatch.context() as patched:
        patched.setattr(InProcessCoreClient, "acknowledge", die)
        with pytest.raises(RuntimeError, match="process died"):
            chat.send_message(conversation.id, "xong chưa?")

    chat.send_message(conversation.id, "xong chưa?")

    notices = [m for m in fake.calls[0].messages if "approval_decided" in m.content]
    assert len(notices) == 1
    stored = stored_messages(owner_session, conversation)
    assert [m.role for m in stored].count(MessageRole.SYSTEM_EVENT.value) == 1
    with rc.session_factory() as session:
        assert events.undelivered(session, conversation.id) == []
