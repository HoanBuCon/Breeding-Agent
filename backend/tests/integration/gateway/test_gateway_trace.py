"""What a tool records for people stays out of what the model reads, also on a replay."""

from batch_support import run_batch
from company_rows import add_conversation, add_message, build_world, invocations
from gw_dummies import Runs, dummy

from helpdesk.contract.tools import ToolCall
from helpdesk.gateway.gateway import STORED_TRACE_KEY, ToolGateway, recorded_result
from helpdesk.gateway.tools.registry import ToolOutcome, ToolRegistry
from helpdesk.policy.engine import PolicyEngine

TRACE = {"retrieval_mode": "hybrid", "stage_scores": {"KB-001#1": {"dense": 0.5}}}


def traced(env, args) -> ToolOutcome:
    return ToolOutcome(status="ok", data={"echo": "x"}, trace=TRACE)


def test_the_trace_is_stored_but_the_model_never_sees_it(rc, owner_session):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, verified=world.alice)
    msg = add_message(owner_session, conv.id)
    gateway = ToolGateway(
        rc, ToolRegistry([dummy("traced", Runs(), behaviour=traced)]), PolicyEngine(rc.clock)
    )
    call = ToolCall("call_1", "traced", "{}")

    first = run_batch(gateway, conv.id, msg.id, [call], writes_left=3, request_id="r").results[0]
    again = run_batch(gateway, conv.id, msg.id, [call], writes_left=3, request_id="r").results[0]

    stored = invocations(owner_session)[0].result or {}
    assert stored[STORED_TRACE_KEY] == TRACE
    assert first.content == {
        "status": "ok",
        "data": {"echo": "x"},
        "policy": {"rule_ids": [], "hint": ""},
    }
    assert again.content == first.content
    recorded = recorded_result(owner_session, conv.id, msg.id, call)
    assert recorded is not None and "trace" not in recorded.text
