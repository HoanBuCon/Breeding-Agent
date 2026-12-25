from datetime import timedelta

import pytest
from company_rows import add_conversation, build_world
from sqlalchemy import select
from ticket_rows import agent_ctx, all_tickets, events_of, incident_draft, verified_ctx

from helpdesk.core.errors import DomainError
from helpdesk.models.audit import AuditLog
from helpdesk.models.enums import TicketStatus, TicketType
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.tickets import filing, transitions


@pytest.fixture
def world(owner_session):
    return build_world(owner_session, locked=False)


def conversation_of(owner_session, public_id: str, source_key: str = "source-1"):
    return add_conversation(owner_session, public_id, source_key=source_key)


def escalate(session, clock, ctx, summary="Cần gặp kỹ thuật viên", reason="Người dùng yêu cầu"):
    return filing.escalate_to_human(
        session, ctx, summary=summary, reason=reason, policy=PolicyEngine(clock), clock=clock
    )


def create(session, clock, ctx, **draft):
    return filing.create_ticket(
        session, ctx, incident_draft(**draft), policy=PolicyEngine(clock), clock=clock
    )


def test_escalation_flags_the_open_ticket_and_keeps_status_and_queue(
    owner_session, session, frozen_clock, world
):
    conversation = conversation_of(owner_session, "c-1")
    ctx = verified_ctx(world.alice.id, conversation.id)
    opened = create(session, frozen_clock, ctx)

    result = escalate(session, frozen_clock, ctx)

    (ticket,) = all_tickets(session)
    assert result.data["ticket_number"] == opened.data["ticket_number"]
    assert ticket.escalated
    assert (ticket.status, ticket.assigned_group) == ("new", "L2_NETWORK")
    (event,) = events_of(session, ticket, "escalated")
    assert event.payload["reason"] == "Người dùng yêu cầu"
    assert escalate(session, frozen_clock, ctx).data["already_escalated"] is True
    assert len(events_of(session, ticket, "escalated")) == 1
    query = select(AuditLog).where(AuditLog.action == "ticket.escalate")
    assert {row.outcome for row in session.scalars(query)} == {"success"}


def test_escalation_without_a_ticket_opens_a_flagged_inquiry_once(
    owner_session, session, frozen_clock, world
):
    conversation = conversation_of(owner_session, "c-1")
    ctx = verified_ctx(world.alice.id, conversation.id)

    first = escalate(session, frozen_clock, ctx)
    second = escalate(session, frozen_clock, ctx)

    (ticket,) = all_tickets(session)
    assert (ticket.type, ticket.escalated, ticket.requester_id) == (
        TicketType.INQUIRY.value,
        True,
        world.alice.id,
    )
    assert first.data["ticket_number"] == second.data["ticket_number"] == ticket.number
    assert ticket.number.startswith("INQ-")


@pytest.mark.parametrize(("verified", "group"), [(True, "IT_ADMIN"), (False, "L1")])
def test_a_handoff_of_a_protected_account_goes_to_it_admin_once_verified(
    owner_session, session, frozen_clock, world, verified, group
):
    world.alice_account.is_privileged = True
    owner_session.commit()
    conversation = conversation_of(owner_session, "c-1")
    if verified:
        ctx = verified_ctx(world.alice.id, conversation.id)
    else:
        ctx = agent_ctx(conversation.id, claimed_employee_id=world.alice.id)

    escalate(session, frozen_clock, ctx)

    (ticket,) = all_tickets(session)
    assert ticket.assigned_group == group


def test_a_finished_ticket_is_not_escalated_a_new_one_is_opened(
    owner_session, session, frozen_clock, world
):
    conversation = conversation_of(owner_session, "c-1")
    ctx = verified_ctx(world.alice.id, conversation.id)
    done = create(session, frozen_clock, ctx)
    (old,) = all_tickets(session)
    transitions.change_status(session, ctx, old, TicketStatus.CANCELLED, clock=frozen_clock)

    result = escalate(session, frozen_clock, ctx)

    assert result.data["ticket_number"] != done.data["ticket_number"]
    assert not old.escalated


def test_escalation_text_is_validated(owner_session, session, frozen_clock, world):
    conversation = conversation_of(owner_session, "c-1")

    for summary, reason in (("", "r"), ("s" * 4001, "r"), ("s", "r" * 301)):
        with pytest.raises(DomainError) as caught:
            escalate(session, frozen_clock, agent_ctx(conversation.id), summary, reason)
        assert caught.value.code == "invalid_ticket_text"


def test_an_anonymous_source_gets_three_tickets_per_hour(
    owner_session, session, frozen_clock, world
):
    conversations = [conversation_of(owner_session, f"c-{n}") for n in range(4)]
    for number, conversation in enumerate(conversations[:3]):
        created = create(
            session, frozen_clock, agent_ctx(conversation.id), service_code=f"SV-0{number + 1}"
        )
        assert created.ok

    with pytest.raises(DomainError) as caught:
        create(session, frozen_clock, agent_ctx(conversations[3].id), service_code="SV-04")

    assert caught.value.code == "ticket_rate_limited"
    assert "Vui lòng" in caught.value.message
    assert len(all_tickets(session)) == 3


def test_the_quota_window_slides(owner_session, session, frozen_clock, world):
    conversations = [conversation_of(owner_session, f"c-{n}") for n in range(4)]
    for number, conversation in enumerate(conversations[:3]):
        create(session, frozen_clock, agent_ctx(conversation.id), service_code=f"SV-0{number + 1}")

    frozen_clock.advance(timedelta(hours=1, minutes=1))
    result = create(session, frozen_clock, agent_ctx(conversations[3].id), service_code="SV-04")

    assert result.ok


def test_a_system_handoff_ignores_the_quota(owner_session, session, frozen_clock, world):
    for number in range(3):
        conversation = conversation_of(owner_session, f"c-{number}")
        create(session, frozen_clock, agent_ctx(conversation.id), service_code=f"SV-0{number + 1}")
    last = conversation_of(owner_session, "c-9")
    system = ActionContext(
        channel="system", conversation_id=last.id, source_key="source-1", identity_level="anonymous"
    )

    result = escalate(session, frozen_clock, system, reason="Hết ngân sách bước")

    assert result.ok
    assert result.data["escalated"] is True


def test_an_anonymous_user_over_the_quota_can_still_escalate_an_existing_ticket(
    owner_session, session, frozen_clock, world
):
    conversations = [conversation_of(owner_session, f"c-{n}") for n in range(3)]
    for number, conversation in enumerate(conversations):
        create(session, frozen_clock, agent_ctx(conversation.id), service_code=f"SV-0{number + 1}")

    result = escalate(session, frozen_clock, agent_ctx(conversations[0].id))

    assert result.data["escalated"] is True
    assert len(all_tickets(session)) == 3
