"""The demo database shows every kind of work a tester should find (``make try``)."""

from datetime import UTC, datetime

from seed_helpers import truncate
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.clock import FrozenClock
from helpdesk.models.enums import TicketStatus
from helpdesk.models.itsm import ApprovalRequest
from helpdesk.seed import populate
from helpdesk.seed.activity import add_activity


def test_demo_data_can_be_built_on_any_day_of_the_week_and_covers_every_status(
    owner_engine, secret
):
    # A Monday early morning, a Friday evening and a Sunday: the past is counted in working days.
    for moment in (
        datetime(2026, 12, 28, 1, tzinfo=UTC),
        datetime(2026, 12, 25, 13, tzinfo=UTC),
        datetime(2026, 12, 27, 5, tzinfo=UTC),
    ):
        truncate(owner_engine)
        populate(owner_engine, clock=FrozenClock(moment), secret=secret)

        counts = add_activity(owner_engine, clock=FrozenClock(moment), secret=secret)

        assert set(counts) == {status.value for status in TicketStatus}
        with Session(owner_engine) as session:
            waiting = session.scalars(
                select(ApprovalRequest.id).where(ApprovalRequest.status == "pending")
            )
            assert len(waiting.all()) == 2
    truncate(owner_engine)
