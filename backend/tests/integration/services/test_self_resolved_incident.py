"""FR-TKT-06: the record of an incident the user fixed themselves."""

import pytest
from company_rows import add_conversation, build_world
from ticket_rows import agent_ctx, all_tickets, events_of, incident_draft, logged_in_ctx

from helpdesk.core.errors import DomainError
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.desk import requester_view, ticket_lifecycle, ticket_queue
from helpdesk.services.tickets import filing


@pytest.fixture
def setup(owner_session):
    world = build_world(owner_session, locked=False)
    conversation = add_conversation(owner_session)
    return world, conversation


@pytest.fixture
def record(session, frozen_clock):
    def run(ctx, **draft):
        return filing.record_self_resolved_incident(
            session, ctx, incident_draft(**draft), policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        )  # fmt: skip

    return run


def portal_ctx(employee) -> ActionContext:
    return ActionContext(
        channel="portal", actor_employee_id=employee.id, role=employee.role,
        authenticated_employee_id=employee.id, identity_level="authenticated",
    )  # fmt: skip


def queued(session, clock, world) -> list[str]:
    rows, total = ticket_queue.queue(session, portal_ctx(world.carol), clock=clock)
    assert total == len(rows)
    return [row["number"] for row in rows]


def test_the_record_is_born_resolved_and_stays_visible_to_it(setup, session, frozen_clock, record):
    world, conversation = setup

    result = record(logged_in_ctx(world.alice.id, conversation.id), service_code="SV-13")

    number = result.data["ticket_number"]
    (ticket,) = all_tickets(session)
    assert (ticket.status, ticket.service_code) == ("resolved", "SV-12")
    assert ticket.resolved_at == frozen_clock.now()
    assert [e.payload["status"] for e in events_of(session, ticket)] == ["resolved"]
    # A record made too early must not be hidden from IT.
    assert queued(session, frozen_clock, world) == [number]


def test_it_is_refused_while_it_holds_a_ticket_for_the_conversation(
    setup, session, frozen_clock, record
):
    world, conversation = setup
    ctx = logged_in_ctx(world.alice.id, conversation.id)
    held, _ = filing.open_ticket(session, ctx, incident_draft(), clock=frozen_clock)

    with pytest.raises(DomainError) as refused:
        record(ctx, subcategory="internet")

    assert refused.value.code == "ticket_already_with_it"
    assert held.number in refused.value.message
    assert queued(session, frozen_clock, world) == [held.number]


def test_anonymous_records_and_tickets_have_separate_allowances(
    owner_session, setup, session, frozen_clock, record
):
    def anonymous(name: str) -> ActionContext:
        return agent_ctx(add_conversation(owner_session, name, source_key="source-1").id)

    def file(name: str):
        return filing.create_ticket(
            session,
            anonymous(name),
            incident_draft(),
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        )

    def assert_over_quota(action) -> None:
        with pytest.raises(DomainError) as refused:
            action()
        assert refused.value.code == "ticket_rate_limited"
        session.rollback()

    for index in range(filing.ANONYMOUS_TICKETS_PER_SOURCE):
        assert record(anonymous(f"record-{index}")).ok
        session.commit()
    assert_over_quota(lambda: record(anonymous("record-last")))
    # The records did not use up what a real problem needs.
    for index in range(filing.ANONYMOUS_TICKETS_PER_SOURCE):
        assert file(f"ticket-{index}").ok
        session.commit()
    assert_over_quota(lambda: file("ticket-last"))


def test_the_requester_sees_the_record_and_can_reopen_it(setup, session, frozen_clock, record):
    world, conversation = setup
    ctx = logged_in_ctx(world.alice.id, conversation.id)
    number = record(ctx).data["ticket_number"]

    rows, _ = requester_view.my_tickets(session, portal_ctx(world.alice), clock=frozen_clock)
    reopened = ticket_lifecycle.reopen_ticket(
        session,
        portal_ctx(world.alice),
        number,
        "Lỗi bị lại",
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    assert [(row["number"], row["status"]) for row in rows] == [(number, "resolved")]
    assert reopened.ok
    assert queued(session, frozen_clock, world) == [number]
