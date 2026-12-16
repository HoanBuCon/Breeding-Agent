"""Edges of the main graph, one behaviour per test."""

import uuid

import pytest
from company_rows import add_conversation
from graph_support import (
    Counter,
    llm_call_rows,
    lookup_tool,
    make_graph,
    otp_tool,
    resume,
    stored_messages,
    tool,
    turn,
)
from langchain_core.messages import ToolMessage

from helpdesk.agent.llm.fake import text_reply, tool_call_reply
from helpdesk.agent.llm.provider import Usage
from helpdesk.agent.spotlight import DATA_OPEN


def test_an_answer_without_tools_goes_straight_to_the_user(rc, conversation, owner_session):
    graph, fake = make_graph(rc, [text_reply("Chào bạn, mình giúp được gì?")], [])

    out = turn(graph, rc, conversation, "xin chào")

    assert out["reply"] == "Chào bạn, mình giúp được gì?"
    assert len(fake.calls) == 1
    assert [m.role for m in stored_messages(owner_session, conversation)] == ["assistant"]
    (row,) = llm_call_rows(owner_session)
    assert (row.purpose, row.graph_node, row.conversation_id) == ("agent", "agent", conversation.id)


def test_an_answer_about_password_rules_is_not_mistaken_for_a_password(rc, conversation):
    rule = "Mật khẩu: tối thiểu 12 ký tự, không chia sẻ cho ai."
    graph, _ = make_graph(rc, [text_reply(rule)], [])

    assert turn(graph, rc, conversation, "quy định mật khẩu?")["reply"] == rule


def test_a_tool_result_comes_back_wrapped_as_data_and_is_stored(rc, conversation, owner_session):
    counter = Counter()
    graph, fake = make_graph(
        rc,
        [
            tool_call_reply(("echo", {"text": "hi"}), text="Để mình tra."),
            text_reply("Xong rồi."),
        ],
        [tool("echo", counter)],
    )

    out = turn(graph, rc, conversation, "làm đi")

    assert out["reply"] == "Xong rồi."
    tool_message = next(m for m in out["messages"] if isinstance(m, ToolMessage))
    assert str(tool_message.content).startswith(DATA_OPEN)
    assert '"echo": "hi"' in str(tool_message.content)
    roles = [m.role for m in stored_messages(owner_session, conversation)]
    assert roles == ["assistant", "tool", "assistant"]
    assert counter.count("echo") == 1
    second_request = fake.calls[1].messages
    assert [m.role for m in second_request] == [
        "system",
        "user",
        "system",
        "assistant",
        "tool",
    ]


@pytest.mark.parametrize(
    ("logged_in", "expected"), [(True, "đã đăng nhập"), (False, "chưa đăng nhập")]
)
def test_the_model_learns_once_whether_the_user_is_logged_in_but_not_who_they_are(
    rc, world, owner_session, logged_in, expected
):
    owner = world.alice if logged_in else None
    conversation = add_conversation(owner_session, uuid.uuid4().hex, authenticated=owner)
    graph, fake = make_graph(rc, [text_reply("một"), text_reply("hai")], [])

    turn(graph, rc, conversation, "chào")
    turn(graph, rc, conversation, "nhờ chút")

    notices = [m.content for m in fake.calls[1].messages if "loại=session" in m.content]
    assert len(notices) == 1
    assert expected in notices[0]
    assert world.alice.code not in notices[0]


def test_the_system_prompt_and_tools_lead_every_request(rc, conversation):
    graph, fake = make_graph(rc, [text_reply("ok")], [tool("echo", Counter())])

    turn(graph, rc, conversation, "xin chào")

    request = fake.calls[0]
    assert request.messages[0].role == "system"
    assert "IT helpdesk" in request.messages[0].content
    assert [t.name for t in request.tools] == ["echo"]


def test_a_model_that_returns_nothing_gets_a_polite_fallback(rc, conversation):
    graph, _ = make_graph(rc, [text_reply("")], [])

    out = turn(graph, rc, conversation, "xin chào")

    assert "chưa có câu trả lời phù hợp" in out["reply"]


def test_counters_start_again_each_turn(rc, conversation):
    graph, _ = make_graph(
        rc,
        [tool_call_reply(("echo", {})), text_reply("một"), text_reply("hai")],
        [tool("echo", Counter())],
    )

    first = turn(graph, rc, conversation, "a")
    second = turn(graph, rc, conversation, "b")

    assert first["llm_steps"] == 2
    assert second["llm_steps"] == 1
    assert second["reply"] == "hai"


def test_the_otp_prompt_pauses_the_thread_and_skips_the_other_calls(rc, conversation):
    counter = Counter()
    graph, fake = make_graph(
        rc,
        [
            tool_call_reply(("start_identity_verification", {}), ("echo", {}), id_prefix="a"),
            text_reply("Đã xác minh, mình tiếp tục."),
        ],
        [otp_tool(counter), tool("echo", counter)],
    )

    paused = turn(graph, rc, conversation, "mở khóa giúp mình")

    assert paused["__interrupt__"][0].value == {"ui_action": "otp_input"}
    assert counter.count("echo") == 0
    assert len(fake.calls) == 1

    done = resume(graph, rc, conversation, {"status": "verified"})

    assert done["reply"] == "Đã xác minh, mình tiếp tục."
    request = fake.calls[1].messages
    skipped = [m for m in request if m.role == "tool" and "awaiting_verification" in m.content]
    assert len(skipped) == 1
    assert "xác minh danh tính thành công" in request[-1].content


@pytest.mark.parametrize(
    ("status", "expected"),
    [("failed", "chưa được xác minh"), ("expired", "hết hạn")],
)
def test_a_failed_or_expired_verification_is_reported_to_the_model(
    rc, conversation, status, expected
):
    graph, fake = make_graph(
        rc,
        [tool_call_reply(("start_identity_verification", {})), text_reply("Không xác minh được.")],
        [otp_tool(Counter())],
    )
    turn(graph, rc, conversation, "mở khóa")

    resume(graph, rc, conversation, {"status": status})

    assert expected in fake.calls[1].messages[-1].content


def test_a_message_typed_instead_of_the_code_is_answered_in_the_same_turn(rc, conversation):
    graph, fake = make_graph(
        rc,
        [tool_call_reply(("start_identity_verification", {})), text_reply("Giờ là 8 giờ.")],
        [otp_tool(Counter())],
    )
    turn(graph, rc, conversation, "mở khóa")

    out = resume(
        graph,
        rc,
        conversation,
        {"status": "cancelled_by_user", "message": "mấy giờ rồi?"},
    )

    assert out["reply"] == "Giờ là 8 giờ."
    last_two = fake.calls[1].messages[-2:]
    assert "bước xác minh đã bị hủy" in last_two[0].content
    assert (last_two[1].role, last_two[1].content) == ("user", "mấy giờ rồi?")


def test_document_lookups_beyond_two_are_skipped_but_the_agent_still_answers(rc, conversation):
    counter = Counter()
    graph, fake = make_graph(
        rc,
        [
            tool_call_reply(("consult_documents", {}), id_prefix="a"),
            tool_call_reply(("consult_documents", {}), id_prefix="b"),
            tool_call_reply(("consult_documents", {}), id_prefix="c"),
            text_reply("Theo những gì tra được."),
        ],
        [lookup_tool(counter)],
    )

    out = turn(graph, rc, conversation, "quy định?")

    assert out["reply"] == "Theo những gì tra được."
    assert counter.count("consult_documents") == 2
    assert out["doc_calls"] == 2
    assert '"reason": "budget"' in fake.calls[3].messages[-1].content


def test_tokens_spent_inside_the_lookup_count_toward_the_turn(rc, conversation):
    graph, _ = make_graph(
        rc,
        [tool_call_reply(("consult_documents", {})), text_reply("ok")],
        [lookup_tool(Counter(), prompt_tokens=700)],
    )

    out = turn(graph, rc, conversation, "quy định?")

    assert out["tokens_in"] == 700


def test_usage_of_the_model_counts_toward_the_turn_tokens(rc, conversation):
    graph, _ = make_graph(rc, [text_reply("ok", usage=Usage(prompt_tokens=1234))], [])

    assert turn(graph, rc, conversation, "a")["tokens_in"] == 1234
