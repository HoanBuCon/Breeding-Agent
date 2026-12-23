"""FR-PLT-06: the IT admin sees the state of the ticket sync and asks for another attempt."""

from datetime import timedelta

import pytest
from api_support import add_ticket
from company_rows import START
from sqlalchemy import func, select

from helpdesk.core.config import TicketDesk
from helpdesk.core.errors import ForbiddenError
from helpdesk.models.audit import AuditLog
from helpdesk.models.integration import TicketSync, WorkerJobState
from helpdesk.models.itsm import Ticket, TicketEvent
from helpdesk.services.context import build_portal_context
from helpdesk.services.integration import status

OVERVIEW = "/desk/sync"
TICKETS = "/desk/sync/tickets"
RETRY_ALL = "/desk/sync/retry"


def _retry(number: str) -> str:
    return f"{TICKETS}/{number}/retry"


def _row(owner_session, ticket, state: str, **values) -> None:
    owner_session.add(TicketSync(ticket_id=ticket.id, state=state, **values))
    owner_session.commit()


@pytest.fixture
def tickets(rc, owner_session, world):
    """One ticket per state, plus one the worker has not looked at."""
    made = {}
    for state in ("synced", "failed", "conflict", "pending", "unseen"):
        number = add_ticket(rc, world.alice)
        made[state] = owner_session.scalars(select(Ticket).where(Ticket.number == number)).one()
    later = START + timedelta(hours=1)
    newest = owner_session.scalar(
        select(func.max(TicketEvent.id)).where(TicketEvent.ticket_id == made["synced"].id)
    )
    _row(owner_session, made["synced"], "synced", external_id="7", last_event_id=newest)
    _row(owner_session, made["failed"], "failed", attempts=1, last_error="GLPI từ chối")
    _row(owner_session, made["conflict"], "conflict", external_id="9", last_error="đã đóng")
    _row(owner_session, made["pending"], "pending", attempts=4, next_attempt_at=later)
    owner_session.add(
        WorkerJobState(name="ticket_sync", started_at=START, finished_at=START, error="hỏng")
    )
    owner_session.commit()
    return made


@pytest.fixture
def admin(api, world):
    return api.browser_of(world.carol)


@pytest.fixture
def glpi(api):
    api.core.rc.settings.ticket_desk = TicketDesk.GLPI


@pytest.mark.parametrize("who", ["dave", "alice", "bob", "owner"])
def test_only_the_it_admin_may_see_or_retry(api, world, glpi, tickets, who):
    browser = api.browser_of(getattr(world, who))

    assert browser.get(OVERVIEW).status_code == 403
    assert browser.get(TICKETS).status_code == 403
    assert browser.post(RETRY_ALL).status_code == 403
    assert browser.post(_retry(tickets["failed"].number)).status_code == 403


def test_the_service_checks_the_role_itself(rc, world):
    with rc.session_factory() as session:
        ctx = build_portal_context(session, world.dave.id, policy_mode="enforce", request_id="test")
        with pytest.raises(ForbiddenError):
            status.overview(session, ctx, enabled=True)
        with pytest.raises(ForbiddenError):
            status.list_tickets(session, ctx, enabled=True, state=None, limit=10, offset=0)


def test_the_overview_counts_states_and_shows_the_last_run(admin, glpi, tickets):
    body = admin.get(OVERVIEW).json()

    assert (body["ticket_desk"], body["enabled"]) == ("glpi", True)
    assert (body["pending"], body["failed"], body["conflict"], body["synced"]) == (2, 1, 1, 1)
    assert body["last_error"] == "hỏng"
    assert body["last_run_started_at"] and body["last_run_finished_at"]


def test_the_list_filters_by_state_and_pages(admin, glpi, tickets):
    everything = admin.get(TICKETS).json()
    pending = admin.get(TICKETS, params={"state": "pending"}).json()
    page = admin.get(TICKETS, params={"limit": 2, "offset": 4}).json()

    assert everything["total"] == 5
    assert {item["ticket_number"] for item in pending["items"]} == {
        tickets["pending"].number,
        tickets["unseen"].number,
    }
    assert (page["total"], len(page["items"])) == (5, 1)
    assert admin.get(TICKETS, params={"limit": 1000}).status_code == 422


@pytest.mark.parametrize("state", ["failed", "conflict", "pending"])
def test_one_ticket_is_put_back_in_the_queue(admin, glpi, tickets, owner_session, state):
    ticket = tickets[state]

    response = admin.post(_retry(ticket.number))

    assert response.status_code == 200, response.text
    assert response.json()["retried"] == 1
    owner_session.expire_all()
    row = owner_session.scalars(select(TicketSync).where(TicketSync.ticket_id == ticket.id)).one()
    assert (row.state, row.attempts, row.next_attempt_at, row.last_error) == (
        "pending",
        0,
        None,
        None,
    )
    (entry,) = owner_session.scalars(
        select(AuditLog).where(AuditLog.action == "integration.retry_sync")
    )
    assert (entry.outcome, entry.ticket_id) == ("success", ticket.id)


def test_every_failed_ticket_is_retried_but_no_conflict(admin, glpi, tickets, owner_session):
    assert admin.post(RETRY_ALL).json()["retried"] == 1

    owner_session.expire_all()
    states = sorted(owner_session.scalars(select(TicketSync.state)))
    assert states == ["conflict", "pending", "pending", "synced"]
    assert admin.post(RETRY_ALL).json()["retried"] == 0


@pytest.mark.parametrize(
    ("number", "status", "code"),
    [("synced", 409, "nothing_to_retry"), ("INC-999999", 404, "ticket_not_found")],
)
def test_there_is_nothing_to_retry(admin, glpi, tickets, number, status, code):
    number = tickets[number].number if number in tickets else number

    response = admin.post(_retry(number))

    assert (response.status_code, response.json()["error"]["code"]) == (status, code)


def test_a_synced_ticket_that_changed_since_counts_as_waiting(admin, glpi, tickets, owner_session):
    owner_session.add(
        TicketEvent(
            ticket_id=tickets["synced"].id,
            actor_type="system",
            event_type="comment",
            payload={},
            created_at=START,
        )
    )
    owner_session.commit()

    body = admin.get(OVERVIEW).json()

    assert (body["pending"], body["synced"]) == (3, 0)


def test_without_an_external_desk_the_sync_is_off(admin, tickets, owner_session):
    body = admin.get(OVERVIEW).json()

    assert (body["ticket_desk"], body["enabled"]) == ("core", False)
    for path in (RETRY_ALL, _retry(tickets["failed"].number)):
        response = admin.post(path)
        assert (response.status_code, response.json()["error"]["code"]) == (409, "sync_disabled")
    owner_session.expire_all()
    assert "failed" in owner_session.scalars(select(TicketSync.state)).all()
