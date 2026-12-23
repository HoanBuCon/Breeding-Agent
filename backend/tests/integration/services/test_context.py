from datetime import timedelta

import pytest
from company_rows import START, add_conversation, build_world
from sqlalchemy import text
from sqlalchemy.orm import Session

from helpdesk.core.config import PolicyMode
from helpdesk.core.errors import DomainError
from helpdesk.policy.context import ActionContext, Channel
from helpdesk.services.context import build_action_context, open_action_context


def build(
    session: Session, conv_id: int, channel: Channel = "agent", mode: PolicyMode = "enforce"
) -> ActionContext:
    return build_action_context(
        session, conv_id, channel=channel, policy_mode=mode, request_id="req-1"
    )


def test_anonymous_conversation(owner_session, session):
    build_world(owner_session)
    conv = add_conversation(owner_session)

    ctx = build(session, conv.id)

    assert ctx.identity_level == "anonymous"
    assert (ctx.effective_employee_id, ctx.department_code, ctx.role) == (None, None, None)
    assert (ctx.source_key, ctx.request_id, ctx.channel) == (conv.source_key, "req-1", "agent")
    assert ctx.conversation_id == conv.id


def test_verified_conversation_takes_department_and_role_from_the_verified_employee(
    owner_session, session
):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, verified=world.carol)

    ctx = build(session, conv.id)

    assert ctx.identity_level == "verified"
    assert (ctx.verified_employee_id, ctx.department_code, ctx.role) == (
        world.carol.id,
        "IT",
        "it_admin",
    )
    assert ctx.verified_at == START - timedelta(minutes=1)
    assert ctx.authenticated_employee_id is None


def test_authenticated_conversation_and_portal_actor(owner_session, session):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, authenticated=world.alice)

    agent_ctx = build(session, conv.id)
    portal_ctx = build(session, conv.id, channel="portal")

    assert agent_ctx.identity_level == "authenticated"
    assert agent_ctx.actor_employee_id is None
    assert portal_ctx.actor_employee_id == world.alice.id
    assert (portal_ctx.department_code, portal_ctx.role) == ("KT", "employee")


def rls_variables(session: Session, conv_id: int) -> tuple[str, ...]:
    open_action_context(
        session, conv_id, channel="agent", policy_mode="enforce", request_id="req-1"
    )
    names = ("authenticated", "department", "role")
    return tuple(
        session.execute(text("SELECT current_setting(:n, true)"), {"n": f"app.{name}"}).scalar_one()
        for name in names
    )


def test_opening_a_context_sets_the_row_level_security_of_the_transaction(owner_session, session):
    world = build_world(owner_session)
    logged_in = add_conversation(owner_session, authenticated=world.alice)
    only_otp = add_conversation(owner_session, "c-2", verified=world.alice)

    assert rls_variables(session, logged_in.id) == ("true", "KT", "employee")
    assert rls_variables(session, only_otp.id)[0] == "false"  # BR-19: an OTP is not a login


def test_a_claim_never_changes_level_department_or_role(owner_session, session):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, claimed=world.carol)

    ctx = build(session, conv.id, mode="shadow")

    assert ctx.claimed_employee_id == world.carol.id
    assert ctx.identity_level == "anonymous"
    assert (ctx.department_code, ctx.role, ctx.effective_employee_id) == (None, None, None)
    assert ctx.policy_mode == "shadow"


def test_unknown_conversation_is_a_domain_error(owner_session, session):
    build_world(owner_session)
    with pytest.raises(DomainError) as caught:
        build(session, 12345)
    assert caught.value.code == "conversation_not_found"


@pytest.mark.parametrize("status", ["closed", "handed_off"])
def test_non_active_conversation_is_a_domain_error(owner_session, session, status):
    build_world(owner_session)
    conv = add_conversation(owner_session, status=status)
    with pytest.raises(DomainError) as caught:
        build(session, conv.id)
    assert caught.value.code == "conversation_not_active"


@pytest.mark.parametrize("left", ["terminated", "pre_hire"])
def test_requester_who_is_not_active_counts_as_nobody(owner_session, session, left):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, verified=world.alice, claimed=world.alice)
    world.alice.employment_status = left
    owner_session.commit()

    ctx = build(session, conv.id)

    assert ctx.identity_level == "anonymous"
    assert (ctx.verified_employee_id, ctx.verified_at, ctx.department_code, ctx.role) == (
        None,
        None,
        None,
        None,
    )


def test_inactive_verified_employee_is_dropped_but_active_login_stays(owner_session, session):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, verified=world.bob, authenticated=world.alice)
    world.bob.employment_status = "terminated"
    owner_session.commit()

    ctx = build(session, conv.id)

    assert ctx.identity_level == "authenticated"
    assert (ctx.authenticated_employee_id, ctx.verified_employee_id) == (world.alice.id, None)
