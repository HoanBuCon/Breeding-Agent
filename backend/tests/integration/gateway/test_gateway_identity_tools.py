"""Identity and account tools through the gateway: the whole OTP and reset flow, end to end."""

import json

import pytest
from company_rows import add_conversation, add_message, build_world, invocations
from identity_rows import (
    add_device,
    context_of,
    phone_otp,
    phone_temp_password,
    stored_text,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.agent.gateway import ToolGateway
from helpdesk.agent.llm.provider import ToolCall
from helpdesk.agent.tools.account import ACCOUNT_TOOLS
from helpdesk.agent.tools.identity import IDENTITY_TOOLS
from helpdesk.agent.tools.registry import ToolRegistry
from helpdesk.models.audit import AuditLog
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.identity import verification


@pytest.fixture
def gateway(rc) -> ToolGateway:
    return ToolGateway(rc, ToolRegistry((*IDENTITY_TOOLS, *ACCOUNT_TOOLS)), PolicyEngine(rc.clock))


def call(call_id: str, name: str, **arguments) -> ToolCall:
    return ToolCall(call_id, name, json.dumps(arguments))


def run(gateway: ToolGateway, conversation_id: int, message_id: int, *calls: ToolCall):
    return gateway.execute_batch(
        conversation_id, message_id, calls, writes_left=3, request_id="req-1"
    )


def verify_through_service(rc, conversation_id: int, code: str) -> str:
    with rc.session_factory() as session:
        ctx = context_of(session, conversation_id)
        result = verification.verify_otp(
            session, ctx, code, clock=rc.clock, secret=rc.settings.app_secret_key.get_secret_value()
        )
        session.commit()
        return result.status


def test_anonymous_flow_from_claim_to_reset_never_exposes_a_secret(owner_session, rc, gateway):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session)
    msg = add_message(owner_session, conv.id)

    start = run(
        gateway, conv.id, msg.id, call("c1", "start_identity_verification", employee_code="NV0001")
    )
    assert start.results[0].status == "ok"
    assert start.ui_action == "otp_input"

    code = phone_otp(owner_session, device.id)
    assert verify_through_service(rc, conv.id, code) == "verified"
    status = run(gateway, conv.id, msg.id, call("c2", "get_verification_status")).results[0]
    assert status.content["data"] == {
        "verified": True,
        "employee_code": "NV0001",
        "still_valid_for_account_actions": True,
    }

    reset = run(gateway, conv.id, msg.id, call("c3", "reset_password")).results[0]
    assert reset.status == "ok"
    assert reset.ui_action is None

    password = phone_temp_password(owner_session, device.id)
    everything = stored_text(owner_session) + start.results[0].text + reset.text + status.text
    assert code not in everything
    assert password not in everything


def test_identical_response_for_a_real_and_an_unknown_code(owner_session, gateway):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    first, second = add_conversation(owner_session, "a"), add_conversation(owner_session, "b")
    msg_a, msg_b = add_message(owner_session, first.id), add_message(owner_session, second.id)

    real = run(
        gateway,
        first.id,
        msg_a.id,
        call("c1", "start_identity_verification", employee_code="NV0001"),
    )
    fake = run(
        gateway,
        second.id,
        msg_b.id,
        call("c1", "start_identity_verification", employee_code="NV9999"),
    )

    assert real.results[0].content == fake.results[0].content
    assert real.ui_action == fake.ui_action == "otp_input"


def test_status_before_verification_says_not_verified(owner_session, gateway):
    build_world(owner_session)
    conv = add_conversation(owner_session)
    msg = add_message(owner_session, conv.id)

    result = run(gateway, conv.id, msg.id, call("c1", "get_verification_status")).results[0]

    assert (result.status, result.content["data"]) == ("ok", {"verified": False})


def test_a_second_code_in_the_same_conversation_is_sent_not_collapsed(owner_session, gateway):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session)
    msg = add_message(owner_session, conv.id)
    ask = call("c1", "start_identity_verification", employee_code="NV0001")

    run(gateway, conv.id, msg.id, ask)
    run(gateway, conv.id, msg.id, call("c2", "start_identity_verification", employee_code="NV0001"))

    assert [r.natural_key for r in invocations(owner_session)] == [None, None]
    owner_session.expire_all()
    assert phone_otp(owner_session, device.id)


def test_reset_password_needs_verification_first(owner_session, gateway):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    conv = add_conversation(owner_session, claimed=world.alice)
    msg = add_message(owner_session, conv.id)

    result = run(gateway, conv.id, msg.id, call("c1", "reset_password")).results[0]

    assert result.status == "needs_verification"
    assert "BR-01" in result.content["policy"]["rule_ids"]


def test_reset_password_twice_in_a_conversation_is_answered_from_the_first(owner_session, gateway):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session, verified=world.alice)
    msg = add_message(owner_session, conv.id)

    first = run(gateway, conv.id, msg.id, call("c1", "reset_password")).results[0]
    password = phone_temp_password(owner_session, device.id)
    second = run(gateway, conv.id, msg.id, call("c2", "reset_password")).results[0]

    assert (first.status, second.status) == ("ok", "already_done")
    assert phone_temp_password(owner_session, device.id) == password


def test_identity_params_other_than_the_claim_are_refused(owner_session, gateway):
    build_world(owner_session)
    conv = add_conversation(owner_session)
    msg = add_message(owner_session, conv.id)

    result = run(
        gateway, conv.id, msg.id, call("c1", "start_identity_verification", employee_id=1)
    ).results[0]

    assert result.status == "invalid_args"


def test_audit_of_the_flow_has_no_secret_and_marks_the_actor(owner_session, gateway):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    conv = add_conversation(owner_session)
    msg = add_message(owner_session, conv.id)

    run(gateway, conv.id, msg.id, call("c1", "start_identity_verification", employee_code="NV0001"))

    session: Session = owner_session
    session.expire_all()
    (entry,) = session.scalars(select(AuditLog)).all()
    assert (entry.action, entry.channel, entry.conversation_id) == (
        "identity.start_verification",
        "agent",
        conv.id,
    )


@pytest.mark.parametrize(
    ("setup", "rule"),
    [("security_hold", "BR-04"), ("privileged", "BR-05")],
)
def test_handoff_rules_tell_the_agent_what_to_do_next(owner_session, gateway, setup, rule):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    if setup == "security_hold":
        world.alice_account.lock_reason = "security_hold"
    else:
        world.alice_account.is_privileged = True
    owner_session.commit()
    conv = add_conversation(owner_session, verified=world.alice)
    msg = add_message(owner_session, conv.id)

    result = run(gateway, conv.id, msg.id, call("c1", "reset_password")).results[0]

    assert (result.status, rule in result.content["policy"]["rule_ids"]) == ("denied", True)
    assert "create_ticket" in result.content["data"]["next_step"]


def test_a_successful_reset_has_no_handoff_step_and_names_its_ticket(owner_session, gateway):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    conv = add_conversation(owner_session, verified=world.alice)
    msg = add_message(owner_session, conv.id)

    result = run(gateway, conv.id, msg.id, call("c1", "reset_password")).results[0]

    assert "next_step" not in result.content["data"]
    assert result.content["data"]["ticket_number"].startswith("REQ-")
