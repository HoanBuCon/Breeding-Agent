import pytest
from company_rows import add_conversation, add_message, build_world
from sqlalchemy.exc import IntegrityError

from helpdesk.services.conversation import trace


def test_seq_is_per_conversation_and_gapless(owner_session, session, frozen_clock):
    build_world(owner_session)
    one = add_conversation(owner_session, "c-1")
    two = add_conversation(owner_session, "c-2")

    seqs = [
        trace.add_message(session, frozen_clock, c.id, role="user", content="x").seq
        for c in (one, one, two, one)
    ]

    assert seqs == [1, 2, 1, 3]


def test_message_keeps_tool_calls_and_rejects_unknown_roles(owner_session, session, frozen_clock):
    build_world(owner_session)
    conv = add_conversation(owner_session)

    message = trace.add_message(
        session,
        frozen_clock,
        conv.id,
        role="assistant",
        content="",
        tool_calls=[{"id": "c1", "name": "t", "arguments": "{}"}],
    )

    assert message.tool_calls == [{"id": "c1", "name": "t", "arguments": "{}"}]
    with pytest.raises(ValueError, match="MessageRole"):
        trace.add_message(session, frozen_clock, conv.id, role="admin", content="x")


def test_invocation_lifecycle(owner_session, session, frozen_clock):
    build_world(owner_session)
    conv = add_conversation(owner_session)
    msg = add_message(owner_session, conv.id)

    row = trace.start_invocation(
        session,
        frozen_clock,
        conversation_id=conv.id,
        message_id=msg.id,
        tool_call_id="1:a",
        tool_name="t",
        arguments={"x": 1},
    )
    assert (row.state, row.decision, row.guard_outcome, row.result) == ("started", None, None, None)
    assert trace.find_invocation(session, conv.id, "1:a") is row
    assert trace.find_done_by_natural_key(session, "k") is None

    trace.finish_invocation(
        session,
        row,
        decision="allow",
        guard_outcome="allow",
        result={"status": "ok"},
        rule_ids=["BR-01"],
        natural_key="k",
        latency_ms=3,
    )

    assert (row.state, row.decision, row.rule_ids, row.latency_ms) == (
        "done",
        "allow",
        ["BR-01"],
        3,
    )
    assert trace.find_done_by_natural_key(session, "k") is row
    assert trace.find_invocation(session, conv.id, "other") is None
    with pytest.raises(ValueError, match="already finished"):
        trace.finish_invocation(session, row, decision="allow", guard_outcome="allow", result={})


def test_finish_needs_a_valid_decision_and_guard_outcome(owner_session, session, frozen_clock):
    build_world(owner_session)
    conv = add_conversation(owner_session)
    row = trace.start_invocation(
        session,
        frozen_clock,
        conversation_id=conv.id,
        message_id=None,
        tool_call_id="x",
        tool_name="t",
        arguments={},
    )

    with pytest.raises(ValueError, match="InvocationDecision"):
        trace.finish_invocation(session, row, decision="maybe", guard_outcome="allow", result={})
    with pytest.raises(ValueError, match="guard outcome"):
        trace.finish_invocation(
            session,
            row,
            decision="allow",
            guard_outcome="pass",  # type: ignore[arg-type]
            result={},
        )
    assert row.state == "started"


def test_same_call_id_twice_in_a_conversation_is_refused_by_the_database(
    owner_session, session, frozen_clock
):
    build_world(owner_session)
    conv = add_conversation(owner_session)
    args = {
        "conversation_id": conv.id,
        "message_id": None,
        "tool_call_id": "dup",
        "tool_name": "t",
        "arguments": {},
    }
    trace.start_invocation(session, frozen_clock, **args)

    with pytest.raises(IntegrityError), session.begin_nested():
        trace.start_invocation(session, frozen_clock, **args)


def test_arguments_with_secret_keys_are_refused(owner_session, session, frozen_clock):
    build_world(owner_session)
    conv = add_conversation(owner_session)
    with pytest.raises(ValueError, match="secret"):
        trace.start_invocation(
            session,
            frozen_clock,
            conversation_id=conv.id,
            message_id=None,
            tool_call_id="x",
            tool_name="t",
            arguments={"password": "p"},
        )
