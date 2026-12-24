import pytest
from access_rows import add_person
from api_support import add_ticket, give_account
from sqlalchemy import select

from helpdesk.models.audit import AuditLog
from helpdesk.models.itsm import Ticket, TicketEvent


@pytest.fixture
def team(owner_session, world):
    """A third IT agent, an IT agent who cannot log in yet, a terminated one, and a dismissed
    admin: none of the last three may be given a ticket."""
    department = world.access.world.it
    erin = add_person(owner_session, "NV0301", department, role="it_agent", full_name="An Erin")
    give_account(owner_session, erin)
    no_password = add_person(owner_session, "NV0302", department, role="it_agent")
    give_account(owner_session, no_password, password_hash=None, status="not_provisioned")
    gone = add_person(
        owner_session, "NV0303", department, role="it_agent", employment_status="terminated"
    )
    give_account(owner_session, gone)
    disabled = add_person(owner_session, "NV0304", department, role="it_admin")
    give_account(owner_session, disabled, status="disabled")
    owner_session.commit()
    return erin


def assign(browser, number, code):
    return browser.post(f"/desk/tickets/{number}/assign", {"employee_code": code})


def detail(browser, number):
    return browser.get(f"/desk/tickets/{number}").json()


def test_the_staff_list_has_active_it_staff_by_name(api, world, team):
    response = api.browser_of(world.dave).get("/desk/staff")

    assert response.status_code == 200
    rows = response.json()
    assert {row["code"]: row["role"] for row in rows} == {
        world.dave.code: "it_agent",
        world.carol.code: "it_admin",
        team.code: "it_agent",
    }
    assert [row["name"] for row in rows] == sorted(row["name"] for row in rows)
    assert all(set(row) == {"code", "name", "role"} for row in rows)


def test_anyone_in_it_can_give_an_unheld_ticket_to_a_colleague(api, world, rc, team):
    number = add_ticket(rc, world.alice)
    dave = api.browser_of(world.dave)

    response = assign(dave, number, team.code)

    assert response.status_code == 200
    assert response.json()["ticket_number"] == number
    seen = detail(dave, number)
    assert (seen["assignee_code"], seen["assignee_name"]) == (team.code, team.full_name)


def test_only_the_holder_or_an_admin_can_move_a_held_ticket(api, world, rc, team):
    number = add_ticket(rc, world.alice)
    dave, erin = api.browser_of(world.dave), api.browser_of(team)
    dave.post(f"/desk/tickets/{number}/claim")

    stolen = assign(erin, number, team.code)
    passed = assign(dave, number, team.code)
    moved = assign(api.browser_of(world.carol), number, world.dave.code)

    assert (stolen.status_code, stolen.json()["error"]["code"]) == (409, "already_assigned")
    assert passed.status_code == moved.status_code == 200
    assert detail(dave, number)["assignee_code"] == world.dave.code


def test_giving_a_ticket_to_its_holder_changes_nothing_and_adds_no_event(
    api, world, rc, owner_session
):
    number = add_ticket(rc, world.alice)
    dave = api.browser_of(world.dave)
    assign(dave, number, world.dave.code)
    before = detail(dave, number)

    again = assign(dave, number, world.dave.code)

    assert again.status_code == 200
    after = detail(dave, number)
    assert after["updated_at"] == before["updated_at"]
    assert [e["event_type"] for e in after["events"]].count("assigned") == 1
    row = owner_session.scalars(
        select(AuditLog).where(AuditLog.action == "ticket.assign").order_by(AuditLog.id.desc())
    ).first()
    assert row is not None
    assert row.details["changed"] is False


def test_an_invalid_assignee_gets_one_message_whatever_the_reason(api, world, rc, team):
    number = add_ticket(rc, world.alice)
    dave = api.browser_of(world.dave)
    # unknown, not IT, no password, terminated, disabled
    codes = ["NV9999", "NV0001", "NV0302", "NV0303", "NV0304"]

    answers = [assign(dave, number, code) for code in codes]

    assert {a.status_code for a in answers} == {422}
    assert {a.json()["error"]["code"] for a in answers} == {"invalid_assignee"}
    assert len({a.json()["error"]["message"] for a in answers}) == 1
    assert detail(dave, number)["assignee_code"] is None


def test_a_finished_ticket_cannot_be_given_away(api, world, rc, team):
    number = add_ticket(rc, world.alice)
    dave = api.browser_of(world.dave)
    dave.post(f"/desk/tickets/{number}/triage", {})
    dave.post(f"/desk/tickets/{number}/status", {"status": "cancelled"})

    response = assign(dave, number, team.code)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ticket_not_open"


def test_the_assignment_is_audited_and_the_event_names_the_assignee(
    api, world, rc, team, owner_session
):
    number = add_ticket(rc, world.alice)

    assign(api.browser_of(world.dave), number, team.code)

    owner_session.expire_all()
    rows = owner_session.scalars(select(AuditLog).where(AuditLog.action == "ticket.assign")).all()
    (row,) = rows
    assert (row.outcome, row.actor_id) == ("success", world.dave.id)
    assert row.rule_ids == ["SEC-03"]
    assert row.details["ticket_number"] == number
    assert (row.details["changed"], row.details["assignee_code"]) == (True, team.code)
    ticket = owner_session.scalars(select(Ticket).where(Ticket.number == number)).one()
    (event,) = owner_session.scalars(
        select(TicketEvent).where(
            TicketEvent.ticket_id == ticket.id, TicketEvent.event_type == "assigned"
        )
    )
    assert event.payload == {
        "assignee_id": team.id,
        "assignee_code": team.code,
        "assignee_name": team.full_name,
    }


def test_the_requester_never_sees_who_was_assigned(api, world, rc):
    number = add_ticket(rc, world.alice)
    dave = api.browser_of(world.dave)
    dave.post(f"/desk/tickets/{number}/claim")
    assign(api.browser_of(world.carol), number, world.carol.code)

    seen = api.browser_of(world.alice).get(f"/tickets/{number}")

    assert seen.status_code == 200
    assert "assigned" not in [e["event_type"] for e in seen.json()["events"]]
    for secret in (world.dave.full_name, world.carol.full_name, "assignee"):
        assert secret not in seen.text

    row = api.browser_of(world.alice).get("/tickets").json()["items"][0]
    leaked = {"requester_code", "requester_name", "assignee_code", "assignee_name"}
    assert not leaked & row.keys()
