"""Per-turn budgets: LLM steps, write calls and input tokens (AGENT_AND_POLICY section 6)."""

from graph_support import Counter, make_graph, stored_messages, tool, turn
from langchain_core.messages import AIMessage, AnyMessage
from sqlalchemy import select

from helpdesk.agent.llm.convert import missing_tool_results
from helpdesk.agent.llm.fake import text_reply, tool_call_reply
from helpdesk.agent.llm.provider import Usage
from helpdesk.agent.nodes.handoff import HANDOFF_WITH_TICKET
from helpdesk.agent.state import MAX_LLM_STEPS, MAX_WRITE_CALLS
from helpdesk.models.itsm import Ticket


def calls_each_step(count: int, *names: str):
    return [tool_call_reply(*[(n, {}) for n in names], id_prefix=f"s{i}") for i in range(count)]


def handoff_ticket_number(owner_session) -> str:
    owner_session.expire_all()
    return owner_session.scalars(select(Ticket.number)).one()


def history_is_closed(messages: list[AnyMessage]) -> bool:
    return not missing_tool_results(messages)


def test_the_eighth_llm_step_is_the_last_then_a_human_takes_over(rc, conversation, owner_session):
    graph, fake = make_graph(
        rc, calls_each_step(MAX_LLM_STEPS + 2, "echo"), [tool("echo", Counter())]
    )

    out = turn(graph, rc, conversation, "cứ gọi mãi")

    assert len(fake.calls) == MAX_LLM_STEPS
    assert out["reply"] == HANDOFF_WITH_TICKET.format(
        ticket_number=handoff_ticket_number(owner_session)
    )
    assert history_is_closed(out["messages"])


def test_the_step_that_hits_the_limit_does_not_run_its_tools(rc, conversation):
    counter = Counter()
    graph, _ = make_graph(rc, calls_each_step(MAX_LLM_STEPS + 1, "echo"), [tool("echo", counter)])

    turn(graph, rc, conversation, "cứ gọi mãi")

    assert counter.count("echo") == MAX_LLM_STEPS - 1


def test_the_fourth_write_in_a_turn_hands_over_instead_of_running(rc, conversation, owner_session):
    counter = Counter()
    graph, fake = make_graph(
        rc,
        [
            tool_call_reply(("write", {}), ("write", {}), id_prefix="a"),
            tool_call_reply(("write", {}), ("write", {}), id_prefix="b"),
            text_reply("không bao giờ tới"),
        ],
        [tool("write", counter, access="write")],
    )

    out = turn(graph, rc, conversation, "ghi nhiều")

    assert counter.count("write") == MAX_WRITE_CALLS
    assert len(fake.calls) == 2
    assert "ticket" in out["reply"]
    assert history_is_closed(out["messages"])


def test_a_long_batch_drops_the_extra_calls_without_a_handoff(rc, conversation):
    graph, fake = make_graph(
        rc,
        [tool_call_reply(*[("echo", {})] * 6), text_reply("xong")],
        [tool("echo", Counter())],
    )

    out = turn(graph, rc, conversation, "nhiều việc")

    assert out["reply"] == "xong"
    assert len(fake.calls) == 2


def test_input_tokens_over_the_limit_hand_the_turn_over(rc, conversation):
    heavy = Usage(prompt_tokens=35_000)
    graph, fake = make_graph(
        rc,
        [
            tool_call_reply(("echo", {}), id_prefix="a", usage=heavy),
            tool_call_reply(("echo", {}), id_prefix="b", usage=heavy),
            text_reply("không bao giờ tới"),
        ],
        [tool("echo", Counter())],
    )

    out = turn(graph, rc, conversation, "dài")

    assert len(fake.calls) == 2
    assert "ticket" in out["reply"]
    assert history_is_closed(out["messages"])


def test_the_conversation_still_works_after_a_handoff(rc, conversation, owner_session):
    graph, _ = make_graph(
        rc,
        [*calls_each_step(MAX_LLM_STEPS, "echo"), text_reply("Mình đây.")],
        [tool("echo", Counter())],
    )
    turn(graph, rc, conversation, "cứ gọi mãi")

    out = turn(graph, rc, conversation, "còn đó không?")

    assert out["reply"] == "Mình đây."
    assert out["llm_steps"] == 1


def test_the_handoff_ticket_is_opened_once_however_often_it_is_needed(
    rc, conversation, owner_session
):
    graph, _ = make_graph(
        rc,
        [*calls_each_step(MAX_LLM_STEPS, "echo"), *calls_each_step(MAX_LLM_STEPS, "echo")],
        [tool("echo", Counter())],
    )

    turn(graph, rc, conversation, "lần một")
    turn(graph, rc, conversation, "lần hai")

    owner_session.expire_all()
    assert len(owner_session.scalars(select(Ticket)).all()) == 1


def test_handed_over_turns_leave_closed_calls_in_the_stored_history(
    rc, conversation, owner_session
):
    graph, _ = make_graph(rc, calls_each_step(MAX_LLM_STEPS, "echo"), [tool("echo", Counter())])

    out = turn(graph, rc, conversation, "gọi mãi")

    stored = stored_messages(owner_session, conversation)
    tool_calls_stored = sum(len(m.tool_calls or []) for m in stored if m.role == "assistant")
    answers_stored = sum(1 for m in stored if m.role == "tool")
    assert tool_calls_stored == answers_stored
    assert isinstance(out["messages"][-1], AIMessage)
