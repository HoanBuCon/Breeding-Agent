"""How often one person may answer on tickets (every answer is pushed to the external desk)."""

from datetime import timedelta

from access_rows import portal_ctx
from concurrency import run_in_parallel
from external_rows import External
from sqlalchemy.orm import Session
from ticket_rows import incident_draft, logged_in_ctx

from helpdesk.core.errors import RateLimitedError
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.desk import ticket_reply
from helpdesk.services.tickets import filing

LIMIT = ticket_reply.REPLIES_PER_EMPLOYEE


def test_parallel_replies_stop_at_the_hourly_limit_across_tickets(
    external: External, app_engine
) -> None:
    rc, alice = external.rc, external.alice
    with rc.session_factory() as session:
        ctx = logged_in_ctx(alice.id, None)
        numbers = [
            filing.open_ticket(session, ctx, incident_draft(), clock=rc.clock)[0].number
            for _ in range(4)
        ]
        session.commit()
    policy = PolicyEngine(rc.clock)

    def reply(session: Session, index: int) -> None:
        ticket_reply.reply_to_ticket(
            session,
            portal_ctx(alice),
            numbers[index % len(numbers)],
            "Máy vẫn lỗi",
            policy=policy,
            clock=rc.clock,
            secret="s" * 32,
        )

    def burst(size: int) -> list[object]:
        return run_in_parallel(app_engine, reply, workers=size, return_errors=True)

    for index in range(LIMIT - 2):
        with rc.session_factory() as session:
            reply(session, index)
            session.commit()

    refused = [result for result in burst(8) if isinstance(result, RateLimitedError)]

    assert len(refused) == 6
    external.clock.advance(timedelta(hours=1, seconds=1))
    assert burst(1) == [None]
