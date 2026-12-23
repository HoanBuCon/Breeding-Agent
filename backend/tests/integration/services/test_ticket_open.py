from datetime import datetime

import pytest
from company_rows import add_conversation, build_world
from sqlalchemy import select
from ticket_rows import (
    agent_ctx,
    all_tickets,
    events_of,
    incident_draft,
    inquiry_draft,
    logged_in_ctx,
    verified_ctx,
)

from helpdesk.core.clock import VIETNAM_TIME
from helpdesk.core.errors import DomainError
from helpdesk.models.audit import AuditLog
from helpdesk.models.enums import (
    AssignedGroup,
    Impact,
    Priority,
    TicketCategory,
    TicketStatus,
    TicketType,
    Urgency,
)
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.tickets import filing, history, transitions
from helpdesk.services.tickets.filing import TicketDraft


@pytest.fixture
def setup(owner_session):
    world = build_world(owner_session, locked=False)
    conversation = add_conversation(owner_session)
    return world, conversation


def test_requester_comes_from_the_context_never_from_the_draft(setup, session, frozen_clock):
    world, conversation = setup

    ticket, created = filing.open_ticket(
        session, verified_ctx(world.alice.id, conversation.id), incident_draft(), clock=frozen_clock
    )

    assert created
    assert (ticket.requester_id, ticket.affected_employee_id) == (world.alice.id, world.alice.id)
    assert ticket.requester_verification == "otp"
    assert (ticket.channel, ticket.status) == ("agent", "new")


@pytest.mark.parametrize(
    ("make_ctx", "verification", "has_requester"),
    [
        (lambda w, c: logged_in_ctx(w.alice.id, c), "session", True),
        (lambda w, c: verified_ctx(w.alice.id, c), "otp", True),
        (lambda w, c: agent_ctx(c, claimed_employee_id=w.alice.id), "claimed", False),
        (lambda w, c: agent_ctx(c), "none", False),
    ],
)
def test_verification_is_derived_by_the_server(
    setup, session, frozen_clock, make_ctx, verification, has_requester
):
    world, conversation = setup

    ticket, _ = filing.open_ticket(
        session, make_ctx(world, conversation.id), incident_draft(), clock=frozen_clock
    )

    assert ticket.requester_verification == verification
    assert (ticket.requester_id is not None) == has_requester


def test_unverified_reporter_cannot_obtain_p2_by_claiming_high_urgency(
    setup, session, frozen_clock
):
    _, conversation = setup

    ticket, _ = filing.open_ticket(
        session, agent_ctx(conversation.id), incident_draft(), clock=frozen_clock
    )

    assert ticket.priority == "P3"


def test_verified_reporter_gets_the_matrix_priority(setup, session, frozen_clock):
    world, conversation = setup

    ticket, _ = filing.open_ticket(
        session, verified_ctx(world.alice.id, conversation.id), incident_draft(), clock=frozen_clock
    )

    assert ticket.priority == "P2"
    assert ticket.assigned_group == "L2_NETWORK"


def account_draft(subcategory: str = "lockout") -> TicketDraft:
    return incident_draft(
        service_code="SV-02", category=TicketCategory.ACCOUNT, subcategory=subcategory
    )


@pytest.mark.parametrize(
    ("account_state", "group"),
    [
        ({"status": "locked", "lock_reason": "security_hold"}, "IT_ADMIN"),
        ({"is_privileged": True}, "IT_ADMIN"),
        ({"status": "locked", "lock_reason": "failed_logins"}, "L1"),
        ({}, "L1"),
    ],
    ids=["security_hold", "privileged", "failed_logins", "ordinary"],
)
def test_account_tickets_of_protected_accounts_go_to_it_admin(
    setup, owner_session, session, frozen_clock, account_state, group
):
    world, conversation = setup
    for field, value in account_state.items():
        setattr(world.alice_account, field, value)
    owner_session.commit()

    ticket, _ = filing.open_ticket(
        session, verified_ctx(world.alice.id, conversation.id), account_draft(), clock=frozen_clock
    )

    assert ticket.assigned_group == group


def test_other_tickets_of_a_privileged_employee_keep_their_queue(
    setup, owner_session, session, frozen_clock
):
    world, conversation = setup
    world.alice_account.is_privileged = True
    owner_session.commit()

    ticket, _ = filing.open_ticket(
        session, verified_ctx(world.alice.id, conversation.id), incident_draft(), clock=frozen_clock
    )

    assert ticket.assigned_group == "L2_NETWORK"


def test_a_claimed_identity_does_not_reveal_that_the_account_is_protected(
    setup, owner_session, session, frozen_clock
):
    world, conversation = setup
    world.alice_account.is_privileged = True
    owner_session.commit()

    ticket, _ = filing.open_ticket(
        session,
        agent_ctx(conversation.id, claimed_employee_id=world.alice.id),
        account_draft(),
        clock=frozen_clock,
    )

    assert ticket.assigned_group == "L1"


def test_server_set_priority_is_not_capped_so_security_alerts_stay_p2(setup, session, frozen_clock):
    _, conversation = setup
    alert = incident_draft(
        category=TicketCategory.EMAIL,
        subcategory="spam_phishing",
        priority=Priority.P2,
        assigned_group=AssignedGroup.IT_ADMIN,
        impact=Impact.SINGLE_DEGRADED,
        urgency=Urgency.LOW,
    )

    ticket, _ = filing.open_ticket(session, agent_ctx(conversation.id), alert, clock=frozen_clock)

    assert (ticket.priority, ticket.assigned_group, ticket.urgency) == ("P2", "IT_ADMIN", "high")


def test_phishing_report_from_an_unverified_user_is_p3_to_it_admin(setup, session, frozen_clock):
    _, conversation = setup
    report = incident_draft(
        category=TicketCategory.EMAIL,
        subcategory="spam_phishing",
        impact=Impact.SINGLE_DEGRADED,
        urgency=Urgency.LOW,
    )

    ticket, _ = filing.open_ticket(session, agent_ctx(conversation.id), report, clock=frozen_clock)

    assert (ticket.priority, ticket.assigned_group, ticket.urgency) == ("P3", "IT_ADMIN", "high")


@pytest.mark.parametrize(
    ("draft", "priority"),
    [
        (inquiry_draft(), "P4"),
        (inquiry_draft(type=TicketType.SERVICE_REQUEST), "P3"),
        (inquiry_draft(type=TicketType.ACCESS_REQUEST), "P3"),
        (inquiry_draft(type=TicketType.SERVICE_REQUEST, priority=Priority.P4), "P4"),
    ],
)
def test_non_incident_priority_is_the_service_default(
    setup, session, frozen_clock, draft, priority
):
    _, conversation = setup

    ticket, _ = filing.open_ticket(session, agent_ctx(conversation.id), draft, clock=frozen_clock)

    assert ticket.priority == priority


@pytest.mark.parametrize(
    ("ticket_type", "prefix"),
    [
        (TicketType.INCIDENT, "INC-"),
        (TicketType.SERVICE_REQUEST, "REQ-"),
        (TicketType.INQUIRY, "INQ-"),
    ],
)
def test_numbers_use_the_prefix_of_the_type_and_six_digits(
    setup, session, frozen_clock, ticket_type, prefix
):
    _, conversation = setup
    draft = incident_draft(type=ticket_type, service_code="SV-99")

    ticket, _ = filing.open_ticket(session, agent_ctx(conversation.id), draft, clock=frozen_clock)

    assert ticket.number.startswith(prefix)
    assert len(ticket.number) == len(prefix) + 6
    assert ticket.number[len(prefix) :].isdigit()


def test_each_prefix_counts_on_its_own(setup, session, frozen_clock):
    _, conversation = setup
    ctx = agent_ctx(conversation.id)

    first = filing.open_ticket(session, ctx, incident_draft(service_code="A"), clock=frozen_clock)
    second = filing.open_ticket(session, ctx, incident_draft(service_code="B"), clock=frozen_clock)
    other = filing.open_ticket(session, ctx, inquiry_draft(), clock=frozen_clock)

    first_number = int(first[0].number.removeprefix("INC-"))
    assert int(second[0].number.removeprefix("INC-")) == first_number + 1
    assert other[0].number.startswith("INQ-")


def test_the_same_open_service_in_a_conversation_returns_the_old_ticket(
    setup, session, frozen_clock
):
    _, conversation = setup
    ctx = agent_ctx(conversation.id)

    first, created_first = filing.open_ticket(session, ctx, incident_draft(), clock=frozen_clock)
    again, created_again = filing.open_ticket(
        session, ctx, incident_draft(subject="Khác"), clock=frozen_clock
    )

    assert (created_first, created_again) == (True, False)
    assert again.id == first.id
    assert len(all_tickets(session)) == 1


def test_another_service_in_the_same_conversation_gets_its_own_ticket(setup, session, frozen_clock):
    _, conversation = setup
    ctx = agent_ctx(conversation.id)

    first, _ = filing.open_ticket(session, ctx, incident_draft(), clock=frozen_clock)
    second, created = filing.open_ticket(
        session, ctx, incident_draft(service_code="SV-01"), clock=frozen_clock
    )

    assert created
    assert second.id != first.id


def test_a_closed_ticket_does_not_block_a_new_one(setup, session, frozen_clock):
    _, conversation = setup
    ctx = agent_ctx(conversation.id)
    first, _ = filing.open_ticket(session, ctx, incident_draft(), clock=frozen_clock)
    transitions.change_status(session, ctx, first, TicketStatus.CANCELLED, clock=frozen_clock)

    second, created = filing.open_ticket(session, ctx, incident_draft(), clock=frozen_clock)

    assert created
    assert second.id != first.id


def test_an_own_ticket_is_never_deduplicated_and_is_not_found_by_the_dedup_path(
    setup, session, frozen_clock
):
    _, conversation = setup
    ctx = agent_ctx(conversation.id)

    first = filing.open_own_ticket(session, ctx, incident_draft(), clock=frozen_clock)
    second = filing.open_own_ticket(session, ctx, incident_draft(), clock=frozen_clock)
    shared, created = filing.open_ticket(session, ctx, incident_draft(), clock=frozen_clock)

    assert first.id != second.id
    assert (first.intake_key, second.intake_key) == (None, None)
    assert created and shared.intake_key == shared.service_code
    assert len(all_tickets(session)) == 3


def test_tickets_outside_the_agent_channel_are_never_deduplicated(setup, session, frozen_clock):
    world, conversation = setup
    ctx = logged_in_ctx(world.alice.id, conversation.id, channel="portal")

    first, _ = filing.open_ticket(session, ctx, incident_draft(), clock=frozen_clock)
    second, created = filing.open_ticket(session, ctx, incident_draft(), clock=frozen_clock)

    assert created and first.id != second.id
    assert (first.intake_key, second.intake_key) == (None, None)


def test_a_self_resolved_ticket_is_stored_resolved_with_its_timestamp(setup, session, frozen_clock):
    _, conversation = setup

    ticket, _ = filing.open_ticket(
        session,
        agent_ctx(conversation.id),
        incident_draft(),
        clock=frozen_clock,
        status=TicketStatus.RESOLVED,
    )

    assert ticket.status == "resolved"
    assert ticket.resolved_at == frozen_clock.now()


def test_a_ticket_created_pending_approval_starts_with_the_sla_paused(setup, session, frozen_clock):
    _, conversation = setup

    ticket, _ = filing.open_ticket(
        session,
        agent_ctx(conversation.id),
        inquiry_draft(type=TicketType.ACCESS_REQUEST),
        clock=frozen_clock,
        status=TicketStatus.PENDING_APPROVAL,
    )

    assert ticket.sla_paused_since == frozen_clock.now()


@pytest.mark.parametrize(
    "status", [TicketStatus.CLOSED, TicketStatus.TRIAGED, TicketStatus.IN_PROGRESS]
)
def test_other_first_statuses_are_refused(setup, session, frozen_clock, status):
    _, conversation = setup

    with pytest.raises(DomainError) as caught:
        filing.open_ticket(
            session, agent_ctx(conversation.id), incident_draft(), clock=frozen_clock, status=status
        )

    assert caught.value.code == "invalid_ticket_status"


def test_creation_is_recorded_as_an_event(setup, session, frozen_clock):
    _, conversation = setup

    ticket, _ = filing.open_ticket(
        session, agent_ctx(conversation.id), incident_draft(), clock=frozen_clock
    )

    (event,) = events_of(session, ticket)
    assert (event.event_type, event.actor_type) == ("created", "agent")


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        (
            {"category": TicketCategory.ACCOUNT, "subcategory": "wifi"},
            "invalid_ticket_classification",
        ),
        ({"impact": None}, "invalid_ticket_classification"),
        ({"urgency": None}, "invalid_ticket_classification"),
        ({"subject": "   "}, "invalid_ticket_text"),
        ({"description": ""}, "invalid_ticket_text"),
        ({"subject": "x" * 201}, "invalid_ticket_text"),
        ({"description": "x" * 4001}, "invalid_ticket_text"),
        ({"agent_summary": "x" * 4001}, "invalid_ticket_text"),
    ],
)
def test_invalid_drafts_raise_domain_errors_before_writing(
    setup, session, frozen_clock, overrides, code
):
    _, conversation = setup

    with pytest.raises(DomainError) as caught:
        filing.open_ticket(
            session, agent_ctx(conversation.id), incident_draft(**overrides), clock=frozen_clock
        )

    assert caught.value.code == code
    assert all_tickets(session) == []


def test_sla_deadlines_follow_the_priority_in_working_hours(setup, session, frozen_clock):
    world, conversation = setup

    ticket, _ = filing.open_ticket(
        session,
        verified_ctx(world.alice.id, conversation.id),
        incident_draft(impact=Impact.ORG, urgency=Urgency.HIGH),
        clock=frozen_clock,
    )

    assert ticket.priority == "P1"
    assert (ticket.sla_response_due - frozen_clock.now()).total_seconds() == 30 * 60
    # Monday 15:00 in Vietnam: 2.5 hours left today, the other 1.5 hours run on Tuesday morning
    assert ticket.sla_resolve_due == datetime(2026, 1, 6, 9, 30, tzinfo=VIETNAM_TIME)


def test_ticket_data_is_json_safe_with_the_agreed_keys(setup, session, frozen_clock):
    _, conversation = setup
    ticket, _ = filing.open_ticket(
        session, agent_ctx(conversation.id), incident_draft(), clock=frozen_clock
    )

    data = history.ticket_data(ticket)
    assert data["sla_resolve_due"].endswith("+07:00")  # the model shows the hour as given

    assert set(data) == {
        "ticket_number",
        "status",
        "priority",
        "assigned_group",
        "sla_response_due",
        "sla_resolve_due",
    }
    assert all(isinstance(value, str) for value in data.values())


def test_create_ticket_audits_and_reports_reuse(setup, session, frozen_clock):
    world, conversation = setup
    ctx = verified_ctx(world.alice.id, conversation.id)
    policy = PolicyEngine(frozen_clock)

    first = filing.create_ticket(session, ctx, incident_draft(), policy=policy, clock=frozen_clock)
    again = filing.create_ticket(session, ctx, incident_draft(), policy=policy, clock=frozen_clock)

    assert first.ok and first.data["already_existed"] is False
    assert again.data["already_existed"] is True
    assert again.data["ticket_number"] == first.data["ticket_number"]
    entries = list(session.scalars(select(AuditLog).where(AuditLog.action == "ticket.create")))
    assert [e.outcome for e in entries] == ["success", "success"]
    assert [e.details["created"] for e in entries] == [True, False]


def test_create_ticket_refuses_a_bad_pair_with_a_domain_error(setup, session, frozen_clock):
    _, conversation = setup

    with pytest.raises(DomainError):
        filing.create_ticket(
            session,
            agent_ctx(conversation.id),
            TicketDraft(
                type=TicketType.INQUIRY,
                service_code="SV-13",
                category=TicketCategory.EMAIL,
                subcategory="wifi",
                subject="s",
                description="d",
            ),
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        )
