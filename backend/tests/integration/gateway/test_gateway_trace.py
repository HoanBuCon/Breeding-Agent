"""What a tool records for people stays out of what the model reads, also on a replay."""

from company_rows import add_conversation, add_message, build_world, invocations
from gw_dummies import Runs, dummy

from helpdesk.agent.gateway import STORED_TRACE_KEY, ToolGateway, recorded_result
from helpdesk.agent.llm.provider import ToolCall
from helpdesk.agent.tools.registry import ToolOutcome, ToolRegistry
from helpdesk.policy.engine import PolicyEngine

TRACE = {"retrieval_mode": "hybrid", "stage_scores": {"KB-001#1": {"dense": 0.5}}}


def traced(env, args) -> ToolOutcome:
    return ToolOutcome(status="ok", data={"echo": "x"}, trace=TRACE)


def traced_gateway(rc) -> ToolGateway:
    registry = ToolRegistry([dummy("traced", Runs(), behaviour=traced)])
    return ToolGateway(rc, registry, PolicyEngine(rc.clock))


def test_the_trace_is_stored_but_the_model_never_sees_it(rc, owner_session):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, verified=world.alice)
    msg = add_message(owner_session, conv.id)
    gateway = ToolGateway(
        rc, ToolRegistry([dummy("traced", Runs(), behaviour=traced)]), PolicyEngine(rc.clock)
    )
    call = ToolCall("call_1", "traced", "{}")

    first = gateway.execute_batch(conv.id, msg.id, [call], writes_left=3, request_id="r").results[0]
    again = gateway.execute_batch(conv.id, msg.id, [call], writes_left=3, request_id="r").results[0]

    stored = invocations(owner_session)[0].result or {}
    assert stored[STORED_TRACE_KEY] == TRACE
    assert first.content == {
        "status": "ok",
        "data": {"echo": "x"},
        "policy": {"rule_ids": [], "hint": ""},
    }
    assert again.content == first.content


def test_a_result_read_back_from_the_record_is_free_of_the_trace(rc, owner_session):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, verified=world.alice)
    msg = add_message(owner_session, conv.id)
    gateway = ToolGateway(
        rc, ToolRegistry([dummy("traced", Runs(), behaviour=traced)]), PolicyEngine(rc.clock)
    )
    call = ToolCall("call_1", "traced", "{}")
    gateway.execute_batch(conv.id, msg.id, [call], writes_left=3, request_id="r")

    result = recorded_result(owner_session, conv.id, msg.id, call)

    assert result is not None and STORED_TRACE_KEY not in result.content
    assert "trace" not in result.text


def test_a_tool_without_a_trace_stores_none(rc, owner_session):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, verified=world.alice)
    msg = add_message(owner_session, conv.id)
    gateway = ToolGateway(rc, ToolRegistry([dummy("plain", Runs())]), PolicyEngine(rc.clock))

    gateway.execute_batch(
        conv.id, msg.id, [ToolCall("c", "plain", "{}")], writes_left=3, request_id="r"
    )

    assert STORED_TRACE_KEY not in (invocations(owner_session)[0].result or {})
