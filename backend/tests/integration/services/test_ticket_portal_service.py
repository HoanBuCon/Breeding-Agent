from datetime import timedelta

import pytest
from api_support import add_ticket, build_api_world
from company_rows import run_context
from sqlalchemy import event, select, update

from helpdesk.core.errors import DomainError, ForbiddenError, NotFoundError
from helpdesk.models.audit import AuditLog
from helpdesk.models.enums import SLA_PAUSED_STATUSES, Priority, TicketEventType, TicketStatus
from helpdesk.models.itsm import Ticket, TicketEvent
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.context import build_portal_context
from helpdesk.services.desk import desk_actions, requester_view, ticket_queue, ticket_views
from helpdesk.services.paging import SortOrder
from helpdesk.services.tickets.history import add_event


@pytest.fixture
def rc(settings, app_engine, frozen_clock, seeded_rng):
    return run_context(settings, app_engine, frozen_clock, seeded_rng)


@pytest.fixture
def people(owner_session):
    return build_api_world(owner_session)


@pytest.fixture
def ctx_of(session):
    def build(employee):
        return build_portal_context(session, employee.id, policy_mode="enforce", request_id="test")

    return build


def number_of(rc, people) -> str:
    return add_ticket(rc, people.alice)


def test_the_history_follows_the_order_of_writing_not_the_timestamps(
    session, people, rc, ctx_of, frozen_clock
):
    number = number_of(rc, people)
    dave = ctx_of(people.dave)
    ticket = session.scalars(select(Ticket)).one()
    just_before = frozen_clock.now() - timedelta(milliseconds=4)
    add_event(session, dave, ticket, TicketEventType.ESCALATED, just_before, {})
    session.flush()

    detail = ticket_queue.ticket_detail(session, dave, number, clock=frozen_clock)

    assert [event["event_type"] for event in detail["events"]] == ["created", "escalated"]


def test_the_desk_actions_are_refused_to_an_employee_and_the_refusal_is_audited(
    session, people, rc, ctx_of, frozen_clock
):
    number = number_of(rc, people)
    policy = PolicyEngine(frozen_clock)
    ctx = ctx_of(people.bob)

    results = [
        desk_actions.claim_ticket(session, ctx, number, policy=policy, clock=frozen_clock),
        desk_actions.triage_ticket(
            session, ctx, number, priority=Priority.P1, note=None, policy=policy, clock=frozen_clock
        ),
        desk_actions.change_ticket_status(
            session,
            ctx,
            number,
            TicketStatus.CANCELLED,
            note=None,
            policy=policy,
            clock=frozen_clock,
        ),
        desk_actions.add_ticket_note(
            session, ctx, number, "ghi", policy=policy, clock=frozen_clock
        ),
        desk_actions.assign_ticket(
            session, ctx, number, people.dave.code, policy=policy, clock=frozen_clock
        ),
    ]

    assert [r.decision.reason for r in results] == ["staff_only"] * 5
    ticket = session.scalars(select(Ticket)).one()
    assert (ticket.status, ticket.assignee_id, ticket.priority_confirmed) == ("new", None, False)
    assert not session.scalars(select(TicketEvent).where(TicketEvent.event_type != "created")).all()
    denied = session.scalars(select(AuditLog).where(AuditLog.outcome == "denied")).all()
    assert sorted(row.action for row in denied) == [
        "ticket.add_note",
        "ticket.assign",
        "ticket.change_status",
        "ticket.claim",
        "ticket.triage",
    ]
    assert all(row.rule_ids == ["SEC-03"] for row in denied)


def test_a_refusal_comes_before_not_found_so_staff_status_is_not_probed(
    session, people, ctx_of, frozen_clock
):
    result = desk_actions.claim_ticket(
        session,
        ctx_of(people.bob),
        "INC-999999",
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    assert result.decision.reason == "staff_only"
    with pytest.raises(NotFoundError):
        desk_actions.claim_ticket(
            session,
            ctx_of(people.dave),
            "INC-999999",
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        )


def test_the_desk_reads_refuse_an_employee(session, people, rc, ctx_of, frozen_clock):
    number = number_of(rc, people)

    with pytest.raises(ForbiddenError):
        ticket_queue.list_staff(session, ctx_of(people.alice))
    with pytest.raises(ForbiddenError):
        ticket_queue.queue(session, ctx_of(people.alice), clock=frozen_clock)
    with pytest.raises(ForbiddenError):
        ticket_queue.ticket_detail(session, ctx_of(people.alice), number, clock=frozen_clock)


def test_staff_actions_are_audited_with_the_ticket(session, people, rc, ctx_of, frozen_clock):
    number = number_of(rc, people)

    result = desk_actions.claim_ticket(
        session, ctx_of(people.dave), number, policy=PolicyEngine(frozen_clock), clock=frozen_clock
    )

    assert result.ok
    row = session.scalars(select(AuditLog).where(AuditLog.action == "ticket.claim")).one()
    assert row.outcome == "success"
    assert row.actor_id == people.dave.id
    assert row.details["ticket_number"] == number


def count_statements(session, run) -> int:
    seen: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany):
        seen.append(statement)

    bind = session.get_bind()
    event.listen(bind, "before_cursor_execute", record)
    try:
        run()
    finally:
        event.remove(bind, "before_cursor_execute", record)
    return len(seen)


def test_a_queue_page_costs_the_same_number_of_statements_for_two_rows_or_twelve(
    session, people, rc, ctx_of, frozen_clock
):
    staff = ctx_of(people.dave)

    def claim_and_open(count: int) -> None:
        for _ in range(count):
            number = number_of(rc, people)
            desk_actions.claim_ticket(
                session, staff, number, policy=PolicyEngine(frozen_clock), clock=frozen_clock
            )

    claim_and_open(2)
    session.flush()
    few = count_statements(session, lambda: ticket_queue.queue(session, staff, clock=frozen_clock))
    claim_and_open(10)
    session.flush()
    many = count_statements(session, lambda: ticket_queue.queue(session, staff, clock=frozen_clock))

    rows, total = ticket_queue.queue(session, staff, clock=frozen_clock)
    assert (len(rows), total) == (12, 12)
    assert many == few


def test_the_queue_leaves_out_ended_tickets_but_keeps_resolved_ones(
    session, people, rc, ctx_of, frozen_clock
):
    shown = []
    for status in set(TicketStatus) - set(SLA_PAUSED_STATUSES):
        number = number_of(rc, people)
        session.execute(update(Ticket).where(Ticket.number == number).values(status=status.value))
        if status not in (TicketStatus.CLOSED, TicketStatus.REJECTED, TicketStatus.CANCELLED):
            shown.append(number)

    rows, total = ticket_queue.queue(session, ctx_of(people.dave), clock=frozen_clock)

    assert ({row["number"] for row in rows}, total) == (set(shown), len(shown))


def test_a_queue_row_without_a_requester_has_null_requester_fields(
    session, people, rc, ctx_of, frozen_clock
):
    number = number_of(rc, people)
    session.execute(update(Ticket).where(Ticket.number == number).values(requester_id=None))

    (row,), _ = ticket_queue.queue(session, ctx_of(people.dave), clock=frozen_clock)

    assert (row["requester_code"], row["requester_name"]) == (None, None)


@pytest.mark.parametrize(("order", "direction"), [(SortOrder.ASC, "ASC"), (SortOrder.DESC, "DESC")])
@pytest.mark.parametrize("sort", [*ticket_queue.DeskTicketSort, *requester_view.MyTicketSort])
def test_every_sort_ends_with_the_ticket_id_in_the_same_direction(sort, order, direction):
    ordering = ticket_views.ordering(sort, order, ())

    clause = str(select(Ticket).order_by(*ordering).compile())

    assert clause.rstrip().endswith(f"tickets.id {direction}")


def test_an_invalid_assignee_raises_and_writes_neither_event_nor_success_audit(
    session, people, rc, ctx_of, frozen_clock
):
    number = number_of(rc, people)

    with pytest.raises(DomainError) as refused:
        desk_actions.assign_ticket(
            session,
            ctx_of(people.dave),
            number,
            "NV9999",
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        )

    assert refused.value.code == "invalid_assignee"
    assert not session.scalars(
        select(TicketEvent).where(TicketEvent.event_type == "assigned")
    ).all()
    assert not session.scalars(select(AuditLog).where(AuditLog.action == "ticket.assign")).all()


@pytest.mark.parametrize("current", list(TicketStatus))
def test_the_offered_statuses_are_exactly_the_ones_a_status_change_accepts(
    session, people, rc, ctx_of, frozen_clock, current
):
    number = number_of(rc, people)
    ctx = ctx_of(people.dave)
    accepted = []
    for to in TicketStatus:
        savepoint = session.begin_nested()
        session.execute(
            update(Ticket)
            .where(Ticket.number == number)
            .values(
                status=current.value,
                sla_paused_since=frozen_clock.now() if current in SLA_PAUSED_STATUSES else None,
            )
        )
        session.expire_all()
        try:
            desk_actions.change_ticket_status(
                session,
                ctx,
                number,
                to,
                note=None,
                policy=PolicyEngine(frozen_clock),
                clock=frozen_clock,
            )
            accepted.append(to)
        except DomainError:
            pass
        finally:
            savepoint.rollback()

    assert ticket_queue.next_statuses(current) == accepted
