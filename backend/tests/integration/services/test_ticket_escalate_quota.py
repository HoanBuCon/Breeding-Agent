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


def test_a_second_escalation_changes_nothing(owner_session, session, frozen_clock, world):
    conversation = conversation_of(owner_session, "c-1")
    ctx = verified_ctx(world.alice.id, conversation.id)
    create(session, frozen_clock, ctx)
    escalate(session, frozen_clock, ctx)

    again = escalate(session, frozen_clock, ctx)

    (ticket,) = all_tickets(session)
    assert again.data["already_escalated"] is True
    assert len(events_of(session, ticket, "escalated")) == 1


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


def test_escalation_picks_the_latest_open_ticket(owner_session, session, frozen_clock, world):
    conversation = conversation_of(owner_session, "c-1")
    ctx = verified_ctx(world.alice.id, conversation.id)
    create(session, frozen_clock, ctx, service_code="SV-12")
    latest = create(session, frozen_clock, ctx, service_code="SV-01")

    result = escalate(session, frozen_clock, ctx)

    assert result.data["ticket_number"] == latest.data["ticket_number"]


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


def test_escalation_is_audited_with_what_it_did(owner_session, session, frozen_clock, world):
    conversation = conversation_of(owner_session, "c-1")

    escalate(session, frozen_clock, verified_ctx(world.alice.id, conversation.id))

    (entry,) = session.scalars(select(AuditLog).where(AuditLog.action == "ticket.escalate"))
    assert entry.outcome == "success"
    assert entry.details["created"] is True


@pytest.mark.parametrize(
    ("summary", "reason"), [("", "r"), ("s", " "), ("s" * 4001, "r"), ("s", "r" * 301)]
)
def test_escalation_text_is_validated(owner_session, session, frozen_clock, world, summary, reason):
    conversation = conversation_of(owner_session, "c-1")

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


def test_the_quota_is_per_source(owner_session, session, frozen_clock, world):
    for number in range(3):
        conversation = conversation_of(owner_session, f"a-{number}")
        create(session, frozen_clock, agent_ctx(conversation.id), service_code=f"SV-0{number + 1}")
    stranger = conversation_of(owner_session, "b-1", source_key="source-2")

    result = create(session, frozen_clock, agent_ctx(stranger.id, source_key="source-2"))

    assert result.ok


def test_verified_users_are_not_limited_by_the_anonymous_quota(
    owner_session, session, frozen_clock, world
):
    for number in range(4):
        conversation = conversation_of(owner_session, f"c-{number}")
        result = create(
            session,
            frozen_clock,
            verified_ctx(world.alice.id, conversation.id),
            service_code=f"SV-0{number + 1}",
        )
        assert result.ok


def test_returning_the_existing_ticket_does_not_use_up_the_quota(
    owner_session, session, frozen_clock, world
):
    conversation = conversation_of(owner_session, "c-1")
    ctx = agent_ctx(conversation.id)
    for number in range(3):
        create(session, frozen_clock, ctx, service_code=f"SV-0{number + 1}")

    again = create(session, frozen_clock, ctx, service_code="SV-01")

    assert again.data["already_existed"] is True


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
