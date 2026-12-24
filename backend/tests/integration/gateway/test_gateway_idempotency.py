"""Replays, repeated model ids and the natural key (ADR-017 item 2)."""

import json

from batch_support import run_batch
from company_rows import add_conversation, add_message, build_world, invocations
from gw_dummies import Runs, dummy, otp_prompt
from sqlalchemy import func, select

from helpdesk.contract.tools import ToolCall
from helpdesk.gateway.gateway import ToolGateway
from helpdesk.gateway.tools.registry import ToolOutcome, ToolRegistry
from helpdesk.models.audit import AuditLog
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine


def batch(gateway, conv, msg, *calls, writes_left=3):
    return run_batch(gateway, conv.id, msg.id, calls, writes_left=writes_left, request_id="r")


def audit_count(session) -> int:
    return session.execute(select(func.count()).select_from(AuditLog)).scalar_one()


def test_same_call_replayed_has_one_effect(owner_session, gateway):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, verified=world.alice)
    msg = add_message(owner_session, conv.id)
    call = ToolCall("call_1", "unlock_account", "{}")

    first = batch(gateway, conv, msg, call).results[0]
    again = batch(gateway, conv, msg, call).results[0]

    assert again.content == first.content
    assert audit_count(owner_session) == 1
    assert len(invocations(owner_session)) == 1


def test_new_call_id_in_same_conversation_is_already_done(owner_session, gateway):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, verified=world.alice)
    msg = add_message(owner_session, conv.id)
    first = batch(gateway, conv, msg, ToolCall("call_1", "unlock_account", "{}")).results[0]

    # The agent node ran again and produced another assistant message with a fresh id.
    msg2 = add_message(owner_session, conv.id, seq=2)
    second = batch(gateway, conv, msg2, ToolCall("call_9", "unlock_account", "{}")).results[0]

    assert second.status == "already_done"
    assert second.content["data"] == first.content["data"]
    assert audit_count(owner_session) == 1
    rows = invocations(owner_session)
    assert [r.natural_key is not None for r in rows] == [True, False]
    assert rows[1].state == "done"


def test_same_model_id_in_a_later_message_is_a_new_call(owner_session, gateway):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, verified=world.alice)
    msg = add_message(owner_session, conv.id)
    status = ToolCall("call_1", "get_my_account_status", "{}")
    before = batch(gateway, conv, msg, status).results[0]
    batch(gateway, conv, msg, ToolCall("call_2", "unlock_account", "{}"))

    msg2 = add_message(owner_session, conv.id, seq=2)
    after = batch(gateway, conv, msg2, status).results[0]

    assert before.content["data"]["account_status"] == "locked"
    assert after.content["data"]["account_status"] == "active"  # not the stale stored answer
    assert {r.tool_call_id for r in invocations(owner_session)} >= {
        f"{msg.id}:call_1",
        f"{msg2.id}:call_1",
    }


def test_same_id_with_different_arguments_is_refused_and_handler_not_rerun(owner_session, rc):
    runs = Runs()
    gateway = ToolGateway(
        rc, ToolRegistry([dummy("echo", runs, access="read")]), PolicyEngine(rc.clock)
    )
    build_world(owner_session)
    conv = add_conversation(owner_session)
    msg = add_message(owner_session, conv.id)
    one = ToolCall("call_1", "echo", json.dumps({"text": "a"}))
    other = ToolCall("call_1", "echo", json.dumps({"text": "b"}))

    first = batch(gateway, conv, msg, one).results[0]
    clash = batch(gateway, conv, msg, other).results[0]
    replay = batch(gateway, conv, msg, one).results[0]

    assert first.content["data"] == {"echo": "a"}
    assert clash.content["data"]["code"] == "tool_call_conflict"
    assert replay.content == first.content
    assert runs.calls == 1


def test_replay_asks_for_the_otp_box_again(owner_session, rc):
    runs = Runs()
    spec = dummy("send_otp", runs, access="write", behaviour=otp_prompt)
    gateway = ToolGateway(rc, ToolRegistry([spec]), PolicyEngine(rc.clock))
    build_world(owner_session)
    conv = add_conversation(owner_session)
    msg = add_message(owner_session, conv.id)
    call = ToolCall("call_1", "send_otp", "{}")

    first = batch(gateway, conv, msg, call)
    again = batch(gateway, conv, msg, call)

    assert first.ui_action == again.ui_action == "otp_input"
    assert "ui_action" not in again.results[0].content
    assert runs.calls == 1


def test_a_denied_attempt_does_not_block_a_later_repeat(owner_session, rc):
    outcomes = iter(["denied", "allow"])

    def behaviour(env, args):
        return ToolOutcome("x", decision=Decision(outcome=next(outcomes)))  # type: ignore[arg-type]

    spec = dummy("write", Runs(), access="write", natural_key=lambda c, a: "k", behaviour=behaviour)
    gateway = ToolGateway(rc, ToolRegistry([spec]), PolicyEngine(rc.clock))
    build_world(owner_session)
    conv = add_conversation(owner_session)
    msg = add_message(owner_session, conv.id)

    first = batch(gateway, conv, msg, ToolCall("a", "write", "{}")).results[0]
    second = batch(gateway, conv, msg, ToolCall("b", "write", "{}")).results[0]

    assert (first.status, second.status) == ("x", "x")
    assert [r.decision for r in invocations(owner_session)] == ["denied", "allow"]
    assert [r.natural_key for r in invocations(owner_session)] == [None, "k"]
