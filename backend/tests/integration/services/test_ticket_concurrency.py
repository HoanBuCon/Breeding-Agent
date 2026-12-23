from company_rows import add_conversation, build_world
from concurrency import run_in_parallel
from sqlalchemy import func, select
from ticket_rows import agent_ctx, incident_draft

from helpdesk.core.clock import FrozenClock
from helpdesk.core.errors import DomainError
from helpdesk.models.itsm import Ticket
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.tickets import filing

WORKERS = 8


def test_parallel_requests_for_one_service_create_exactly_one_ticket(
    owner_session, app_engine, frozen_clock
):
    build_world(owner_session, locked=False)
    conversation = add_conversation(owner_session)

    def job(db, _):
        ticket, created = filing.open_ticket(
            db, agent_ctx(conversation.id), incident_draft(), clock=frozen_clock
        )
        return ticket.number, created

    results = run_in_parallel(app_engine, job, workers=WORKERS, return_errors=True)

    assert len({number for number, _ in results}) == 1
    assert [created for _, created in results].count(True) == 1
    owner_session.expire_all()
    assert owner_session.execute(select(func.count()).select_from(Ticket)).scalar_one() == 1


def test_parallel_creations_get_distinct_numbers(owner_session, app_engine, frozen_clock):
    build_world(owner_session, locked=False)
    conversations = [add_conversation(owner_session, f"c-{n}") for n in range(WORKERS)]

    def job(db, index):
        ticket, _ = filing.open_ticket(
            db, agent_ctx(conversations[index].id), incident_draft(), clock=frozen_clock
        )
        return ticket.number

    numbers = run_in_parallel(app_engine, job, workers=WORKERS, return_errors=True)

    assert len(set(numbers)) == WORKERS


def test_parallel_anonymous_requests_cannot_get_past_the_quota(
    owner_session, app_engine, frozen_clock: FrozenClock
):
    build_world(owner_session, locked=False)
    conversations = [
        add_conversation(owner_session, f"c-{n}", source_key="source-1") for n in range(WORKERS)
    ]
    policy = PolicyEngine(frozen_clock)

    def job(db, index):
        return filing.create_ticket(
            db,
            agent_ctx(conversations[index].id),
            incident_draft(service_code=f"SV-{index + 1:02d}"),
            policy=policy,
            clock=frozen_clock,
        )

    outcomes = run_in_parallel(app_engine, job, workers=WORKERS, return_errors=True)

    refused = [o for o in outcomes if isinstance(o, DomainError)]
    assert len(refused) == WORKERS - filing.ANONYMOUS_TICKETS_PER_SOURCE
    assert {e.code for e in refused} == {"ticket_rate_limited"}
    owner_session.expire_all()
    count = owner_session.execute(select(func.count()).select_from(Ticket)).scalar_one()
    assert count == filing.ANONYMOUS_TICKETS_PER_SOURCE
