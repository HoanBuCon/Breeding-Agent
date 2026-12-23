import pytest
from api_support import add_ticket, file_access_request
from sqlalchemy import select

from helpdesk.models.audit import AuditLog
from helpdesk.models.enums import Impact, Urgency
from helpdesk.models.itsm import Ticket, TicketEvent

DESK_REQUESTS = [
    ("get", "/desk/tickets", None),
    ("get", "/desk/tickets/INC-000001", None),
    ("post", "/desk/tickets/INC-000001/claim", None),
    ("post", "/desk/tickets/INC-000001/assign", {"employee_code": "NV0201"}),
    ("get", "/desk/staff", None),
    ("post", "/desk/tickets/INC-000001/triage", {}),
    ("post", "/desk/tickets/INC-000001/status", {"status": "in_progress"}),
    ("post", "/desk/tickets/INC-000001/notes", {"text": "ghi chú"}),
]


def call(browser, method, path, body):
    if method == "get":
        return browser.get(path)
    return browser.post(path, body)


@pytest.mark.parametrize(("method", "path", "body"), DESK_REQUESTS)
@pytest.mark.parametrize("who", ["alice", "bob", "owner"])
def test_an_employee_cannot_use_the_desk(api, world, rc, method, path, body, who):
    add_ticket(rc, world.alice)

    response = call(api.browser_of(getattr(world, who)), method, path, body)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "staff_only"


@pytest.mark.parametrize(("method", "path", "body"), DESK_REQUESTS)
def test_a_visitor_cannot_use_the_desk(api, world, method, path, body):
    assert call(api.browser(), method, path, body).status_code == 401


@pytest.mark.parametrize("who", ["dave", "carol"])
def test_both_it_roles_may_use_the_desk(api, world, rc, who):
    number = add_ticket(rc, world.alice)

    response = api.browser_of(getattr(world, who)).get(f"/desk/tickets/{number}")

    assert response.status_code == 200


def test_the_queue_is_ordered_by_priority_and_filterable(api, world, rc):
    low = add_ticket(rc, world.alice, impact=Impact.SINGLE_DEGRADED, urgency=Urgency.LOW)
    high = add_ticket(rc, world.bob, impact=Impact.ORG, urgency=Urgency.HIGH, service_code="SV-14")
    dave = api.browser_of(world.dave)

    page = dave.get("/desk/tickets").json()

    assert page["total"] == 2
    assert [row["number"] for row in page["items"]] == [high, low]
    only_high = dave.get(f"/desk/tickets?priority={page['items'][0]['priority']}").json()
    assert [row["number"] for row in only_high["items"]] == [high]
    assert dave.get("/desk/tickets?status=closed").json()["total"] == 0
    assert dave.get("/desk/tickets?status=new&status=triaged").json()["total"] == 2
    assert dave.get("/desk/tickets?limit=1").json()["items"][0]["number"] == high
    assert dave.get("/desk/tickets?limit=1&offset=1").json()["items"][0]["number"] == low
    assert dave.get("/desk/tickets?limit=0").status_code == 422


def test_the_detail_shows_how_sure_the_server_is_and_labels_the_ai_text(api, world, rc):
    number = add_ticket(rc, world.alice, agent_summary="Người dùng tự khai là NV0001")

    detail = api.browser_of(world.dave).get(f"/desk/tickets/{number}").json()

    assert detail["requester_verification"] == "session"
    assert detail["requester_code"] == world.alice.code
    assert detail["agent_summary"] == "Người dùng tự khai là NV0001"
    assert detail["agent_summary_label"]
    assert [event["event_type"] for event in detail["events"]] == ["created"]


def test_claiming_assigns_the_ticket_and_a_colleague_cannot_take_it_over(api, world, rc):
    number = add_ticket(rc, world.alice)
    dave, carol = api.browser_of(world.dave), api.browser_of(world.carol)

    first = dave.post(f"/desk/tickets/{number}/claim")
    again = dave.post(f"/desk/tickets/{number}/claim")
    taken = carol.post(f"/desk/tickets/{number}/claim")

    assert first.status_code == again.status_code == 200
    assert taken.status_code == 409
    assert taken.json()["error"]["code"] == "already_assigned"
    detail = dave.get(f"/desk/tickets/{number}").json()
    assert detail["assignee_code"] == world.dave.code
    assert [e["event_type"] for e in detail["events"]].count("assigned") == 1


def test_triage_confirms_the_priority_and_moves_to_triaged(api, world, rc):
    number = add_ticket(rc, world.alice)
    dave = api.browser_of(world.dave)
    before = dave.get(f"/desk/tickets/{number}").json()

    response = dave.post(f"/desk/tickets/{number}/triage", {"note": "Đã xác nhận ưu tiên"})

    assert response.status_code == 200
    after = dave.get(f"/desk/tickets/{number}").json()
    assert after["status"] == "triaged"
    assert after["priority"] == before["priority"]
    assert after["priority_confirmed"] is True
    assert after["sla_resolve_due"] == before["sla_resolve_due"]


def test_triage_can_correct_the_priority_and_the_deadline_follows(api, world, rc):
    number = add_ticket(rc, world.alice, impact=Impact.SINGLE_DEGRADED, urgency=Urgency.LOW)
    dave = api.browser_of(world.dave)
    before = dave.get(f"/desk/tickets/{number}").json()

    dave.post(f"/desk/tickets/{number}/triage", {"priority": "P1"})

    after = dave.get(f"/desk/tickets/{number}").json()
    assert before["priority"] != "P1"
    assert after["priority"] == "P1"
    assert after["sla_resolve_due"] < before["sla_resolve_due"]
    changes = [e for e in after["events"] if e["event_type"] == "priority_changed"]
    assert changes[0]["payload"] == {"from": before["priority"], "to": "P1"}


def test_only_a_new_ticket_can_be_triaged(api, world, rc):
    number = add_ticket(rc, world.alice)
    dave = api.browser_of(world.dave)
    dave.post(f"/desk/tickets/{number}/triage", {})

    again = dave.post(f"/desk/tickets/{number}/triage", {})

    assert again.status_code == 409
    assert again.json()["error"]["code"] == "ticket_not_new"


def test_new_to_triaged_cannot_skip_the_priority_confirmation(api, world, rc):
    number = add_ticket(rc, world.alice)

    response = api.browser_of(world.dave).post(
        f"/desk/tickets/{number}/status", {"status": "triaged"}
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "use_triage"


def test_a_ticket_goes_from_new_to_closed_and_the_requester_sees_the_status(api, world, rc):
    number = add_ticket(rc, world.alice)
    dave = api.browser_of(world.dave)
    dave.post(f"/desk/tickets/{number}/triage", {})

    for step in ("in_progress", "resolved", "closed"):
        response = dave.post(f"/desk/tickets/{number}/status", {"status": step, "note": step})
        assert response.status_code == 200, step

    seen = api.browser_of(world.alice).get(f"/tickets/{number}").json()
    assert seen["status"] == "closed"
    assert [e["event_type"] for e in seen["events"]].count("status_changed") == 4


def test_an_invalid_transition_is_refused_and_leaves_the_ticket_alone(api, world, rc):
    number = add_ticket(rc, world.alice)
    dave = api.browser_of(world.dave)

    response = dave.post(f"/desk/tickets/{number}/status", {"status": "closed"})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_ticket_transition"
    assert dave.get(f"/desk/tickets/{number}").json()["status"] == "new"


def test_staff_cannot_move_a_ticket_that_waits_for_an_approval(api, world, rc, owner_session):
    filed = file_access_request(rc, owner_session, world)
    dave = api.browser_of(world.dave)

    for target in ("resolved", "cancelled", "triaged"):
        response = dave.post(f"/desk/tickets/{filed.ticket_number}/status", {"status": target})
        assert response.status_code == 409, target
        assert response.json()["error"]["code"] == "ticket_awaiting_approval"
    owner_session.expire_all()
    status = owner_session.scalars(
        select(Ticket.status).where(Ticket.number == filed.ticket_number)
    )
    assert status.one() == "pending_approval"


def test_a_note_is_recorded_on_the_ticket_and_audited(api, world, rc, owner_session):
    number = add_ticket(rc, world.alice)

    response = api.browser_of(world.dave).post(
        f"/desk/tickets/{number}/notes", {"text": "Đã gọi điện xác minh thủ công"}
    )

    assert response.status_code == 200
    owner_session.expire_all()
    note = owner_session.scalars(
        select(TicketEvent).where(TicketEvent.event_type == "comment")
    ).one()
    assert note.payload == {"text": "Đã gọi điện xác minh thủ công"}
    assert note.actor_type == "staff"
    assert note.actor_id == world.dave.id
    actions = owner_session.scalars(select(AuditLog.action).where(AuditLog.outcome == "success"))
    assert "ticket.add_note" in actions.all()


def test_an_empty_or_oversized_note_is_refused(api, world, rc):
    number = add_ticket(rc, world.alice)
    dave = api.browser_of(world.dave)

    assert dave.post(f"/desk/tickets/{number}/notes", {"text": "   "}).status_code == 422
    assert dave.post(f"/desk/tickets/{number}/notes", {"text": "x" * 1001}).status_code == 422


def test_a_ticket_is_not_a_duplicate_of_itself(api, world, rc):
    dave = api.browser_of(world.dave)
    number = add_ticket(rc, world.alice)

    refused = dave.post(f"/desk/tickets/{number}/duplicate", {"parent_number": number})

    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "invalid_parent_ticket"


def test_an_unknown_ticket_is_not_found(api, world):
    dave = api.browser_of(world.dave)

    assert dave.get("/desk/tickets/INC-999999").status_code == 404
    assert dave.post("/desk/tickets/INC-999999/claim").status_code == 404


def test_the_requester_never_sees_the_note_of_a_status_change(api, world, rc):
    number = add_ticket(rc, world.alice)
    dave = api.browser_of(world.dave)
    dave.post(f"/desk/tickets/{number}/triage", {"note": "GHI-CHU-TRIAGE-NOI-BO"})
    dave.post(f"/desk/tickets/{number}/status", {"status": "in_progress", "note": "GHI-CHU-DOI-TT"})

    seen = api.browser_of(world.alice).get(f"/tickets/{number}")

    assert "GHI-CHU" not in seen.text
    changes = [e for e in seen.json()["events"] if e["event_type"] == "status_changed"]
    assert [e["payload"] for e in changes] == [
        {"from": "new", "to": "triaged"},
        {"from": "triaged", "to": "in_progress"},
    ]
    assert "GHI-CHU-DOI-TT" in api.browser_of(world.dave).get(f"/desk/tickets/{number}").text


def test_the_queue_rows_name_the_requester_and_the_assignee(api, world, rc):
    number = add_ticket(rc, world.alice)
    dave = api.browser_of(world.dave)
    dave.post(f"/desk/tickets/{number}/claim", None)

    (row,) = dave.get("/desk/tickets").json()["items"]

    assert (row["requester_code"], row["requester_name"]) == (
        world.alice.code,
        world.alice.full_name,
    )
    assert (row["assignee_code"], row["assignee_name"]) == (world.dave.code, world.dave.full_name)


def numbers_of(browser, query: str) -> list[str]:
    response = browser.get(f"/desk/tickets?{query}")
    assert response.status_code == 200
    return [row["number"] for row in response.json()["items"]]


def test_the_queue_sorts_by_subject_ignoring_case_in_both_directions(api, world, rc):
    bravo = add_ticket(rc, world.alice, subject="bravo")
    alpha = add_ticket(rc, world.alice, subject="Alpha")
    charlie = add_ticket(rc, world.alice, subject="charlie")
    dave = api.browser_of(world.dave)

    assert numbers_of(dave, "sort=subject") == [alpha, bravo, charlie]
    assert numbers_of(dave, "sort=subject&order=asc") == [alpha, bravo, charlie]
    assert numbers_of(dave, "sort=subject&order=desc") == [charlie, bravo, alpha]


def test_the_queue_sorts_status_along_the_lifecycle_not_the_alphabet(api, world, rc):
    fresh = add_ticket(rc, world.alice)
    working = add_ticket(rc, world.alice)
    waiting = add_ticket(rc, world.alice)
    dave = api.browser_of(world.dave)
    for number, statuses in (
        (working, ["in_progress"]),
        (waiting, ["in_progress", "pending_user"]),
    ):
        dave.post(f"/desk/tickets/{number}/triage", {})
        for status in statuses:
            assert (
                dave.post(f"/desk/tickets/{number}/status", {"status": status}).status_code == 200
            )

    assert numbers_of(dave, "sort=status") == [fresh, working, waiting]
    assert numbers_of(dave, "sort=status&order=desc") == [waiting, working, fresh]


def test_equal_sort_values_keep_a_stable_order_across_pages(api, world, rc):
    created = [add_ticket(rc, world.alice) for _ in range(4)]
    dave = api.browser_of(world.dave)
    pages = [numbers_of(dave, f"sort=subject&limit=1&offset={offset}") for offset in range(4)]

    assert numbers_of(dave, "sort=subject") == created
    assert [page[0] for page in pages] == created
    descending = [
        numbers_of(dave, f"sort=subject&order=desc&limit=1&offset={offset}")[0]
        for offset in range(4)
    ]
    assert descending == created[::-1]


def test_the_queue_sorts_by_priority_and_deadline_and_update_time(api, world, rc):
    low = add_ticket(rc, world.alice, impact=Impact.SINGLE_DEGRADED, urgency=Urgency.LOW)
    high = add_ticket(rc, world.bob, impact=Impact.ORG, urgency=Urgency.HIGH, service_code="SV-14")
    dave = api.browser_of(world.dave)

    assert numbers_of(dave, "sort=priority") == [high, low]
    assert numbers_of(dave, "sort=priority&order=desc") == [low, high]
    assert numbers_of(dave, "sort=sla_resolve_due") == [high, low]
    dave.post(f"/desk/tickets/{high}/claim", None)
    assert numbers_of(dave, "sort=updated_at&order=desc")[0] == high
    assert numbers_of(dave, "sort=number") == sorted([low, high])


def test_without_a_sort_key_the_queue_keeps_its_urgency_order_whatever_the_direction(
    api, world, rc
):
    low = add_ticket(rc, world.alice, impact=Impact.SINGLE_DEGRADED, urgency=Urgency.LOW)
    high = add_ticket(rc, world.bob, impact=Impact.ORG, urgency=Urgency.HIGH, service_code="SV-14")
    dave = api.browser_of(world.dave)

    assert numbers_of(dave, "") == [high, low]
    assert numbers_of(dave, "order=desc") == [high, low]


@pytest.mark.parametrize(
    "query",
    ["sort=assignee_name", "sort=description", "sort=id;drop", "sort=", "order=sideways"],
)
def test_the_queue_refuses_a_sort_it_does_not_offer(api, world, rc, query):
    add_ticket(rc, world.alice)

    assert api.browser_of(world.dave).get(f"/desk/tickets?{query}").status_code == 422


@pytest.mark.parametrize("path", ["/desk/tickets", "/tickets"])
def test_a_page_is_never_larger_than_100_rows(api, world, rc, path):
    add_ticket(rc, world.alice)
    browser = api.browser_of(world.dave if path.startswith("/desk") else world.alice)

    assert browser.get(f"{path}?limit=100").status_code == 200
    assert browser.get(f"{path}?limit=101").status_code == 422
