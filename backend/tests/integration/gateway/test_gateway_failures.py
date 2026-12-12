"""Handlers that crash, business errors, and conversations that cannot act."""

import logging

import pytest
from company_rows import add_conversation, add_message, build_world, invocations
from gw_dummies import Runs, crash, domain_failure, dummy, write_audit
from sqlalchemy import func, select

from helpdesk.agent.gateway import ToolGateway
from helpdesk.agent.llm.provider import ToolCall
from helpdesk.agent.tools.registry import ToolOutcome, ToolRegistry
from helpdesk.models.audit import AuditLog
from helpdesk.policy.engine import PolicyEngine


def audit_count(session) -> int:
    return session.execute(select(func.count()).select_from(AuditLog)).scalar_one()


def make(rc, *specs):
    return ToolGateway(rc, ToolRegistry(specs), PolicyEngine(rc.clock))


def test_crash_after_writing_rolls_everything_back_and_batch_continues(owner_session, rc, caplog):
    runs = Runs()
    gateway = make(
        rc,
        dummy("boom", runs, access="write", behaviour=crash),
        dummy("fine", runs, access="read"),
    )
    build_world(owner_session)
    conv = add_conversation(owner_session)
    msg = add_message(owner_session, conv.id)
    calls = [
        ToolCall("c1", "boom", '{"text": "S3CRET-123456"}'),
        ToolCall("c2", "fine", '{"text": "hello"}'),
    ]

    with caplog.at_level(logging.DEBUG):
        batch = gateway.execute_batch(conv.id, msg.id, calls, writes_left=2, request_id="r")

    failed, fine = batch.results
    assert failed.status == "error"
    assert failed.content["data"]["code"] == "internal_error"
    assert "S3CRET" not in failed.text
    assert fine.content["data"] == {"echo": "hello"}
    assert audit_count(owner_session) == 0  # the handler's own write is gone
    rows = invocations(owner_session)
    assert [(r.tool_name, r.state, r.decision) for r in rows] == [
        ("boom", "done", "error"),
        ("fine", "done", "allow"),
    ]
    assert "S3CRET" not in caplog.text
    (logged,) = [r.__dict__ for r in caplog.records if r.message == "tool call failed"]
    assert logged["error_type"] == "RuntimeError"
    assert logged["error_location"].startswith("gw_dummies.py:")


def test_domain_error_keeps_the_trace_row_but_not_the_service_writes(owner_session, rc):
    def write_then_fail(env, args):
        write_audit(env)
        return domain_failure(env, args)

    gateway = make(
        rc,
        dummy(
            "refuse",
            Runs(),
            access="write",
            behaviour=write_then_fail,
            natural_key=lambda ctx, args: "k",
        ),
    )
    build_world(owner_session)
    conv = add_conversation(owner_session)
    msg = add_message(owner_session, conv.id)

    result = gateway.execute_batch(
        conv.id, msg.id, [ToolCall("c1", "refuse", "{}")], writes_left=1, request_id="r"
    ).results[0]

    assert result.status == "error"
    assert result.content["data"] == {
        "code": "dummy_failure",
        "message": "Không làm được việc này.",
    }
    assert audit_count(owner_session) == 0
    (row,) = invocations(owner_session)
    assert (row.state, row.decision, row.natural_key) == ("done", "error", None)
    assert row.result is not None and row.result["data"]["code"] == "dummy_failure"


def test_keyboard_interrupt_is_not_swallowed_and_nothing_is_committed(owner_session, rc):
    def interrupt(env, args):
        write_audit(env)
        raise KeyboardInterrupt

    gateway = make(rc, dummy("stop", Runs(), access="write", behaviour=interrupt))
    build_world(owner_session)
    conv = add_conversation(owner_session)
    msg = add_message(owner_session, conv.id)

    with pytest.raises(KeyboardInterrupt):
        gateway.execute_batch(
            conv.id, msg.id, [ToolCall("c1", "stop", "{}")], writes_left=1, request_id="r"
        )

    assert audit_count(owner_session) == 0
    assert invocations(owner_session) == []


def test_unknown_conversation_gets_an_error_and_no_rows(owner_session, gateway):
    build_world(owner_session)

    result = gateway.execute_batch(
        999, 1, [ToolCall("c1", "unlock_account", "{}")], writes_left=1, request_id="r"
    ).results[0]

    assert result.content["data"]["code"] == "conversation_not_found"
    assert invocations(owner_session) == []


def test_closed_conversation_cannot_act(owner_session, gateway):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, verified=world.alice, status="closed")
    msg = add_message(owner_session, conv.id)

    result = gateway.execute_batch(
        conv.id, msg.id, [ToolCall("c1", "unlock_account", "{}")], writes_left=1, request_id="r"
    ).results[0]

    assert result.content["data"]["code"] == "conversation_not_active"
    assert audit_count(owner_session) == 0


def test_a_requester_who_left_the_company_is_treated_as_anonymous(owner_session, gateway):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, verified=world.alice)
    msg = add_message(owner_session, conv.id)
    world.alice.employment_status = "terminated"
    owner_session.commit()

    result = gateway.execute_batch(
        conv.id, msg.id, [ToolCall("c1", "unlock_account", "{}")], writes_left=1, request_id="r"
    ).results[0]

    assert result.status == "needs_verification"


def test_secret_looking_keys_in_tool_data_are_refused(owner_session, rc):
    leaky = dummy(
        "leaky",
        Runs(),
        behaviour=lambda env, args: ToolOutcome("ok", {"otp": "123456"}),
    )
    gateway = make(rc, leaky)
    build_world(owner_session)
    conv = add_conversation(owner_session)
    msg = add_message(owner_session, conv.id)

    result = gateway.execute_batch(
        conv.id, msg.id, [ToolCall("c1", "leaky", "{}")], writes_left=1, request_id="r"
    ).results[0]

    assert result.status == "error"
    assert "123456" not in result.text
