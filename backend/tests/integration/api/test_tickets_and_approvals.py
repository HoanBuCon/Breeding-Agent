from datetime import timedelta

from api_support import JUSTIFICATION, add_resolved_ticket, add_ticket, file_access_request
from sqlalchemy import select

from helpdesk.models.access import GroupMembership
from helpdesk.models.conversations import ConversationEvent
from helpdesk.models.enums import TicketStatus
from helpdesk.models.itsm import ApprovalRequest, Ticket
from helpdesk.policy.context import ActionContext
from helpdesk.services.tickets import transitions


def test_a_person_sees_only_their_own_tickets(api, world, rc):
    mine = add_ticket(rc, world.alice)
    add_ticket(rc, world.bob)

    listing = api.browser_of(world.alice).get("/tickets")

    assert [row["number"] for row in listing.json()["items"]] == [mine]
    assert api.browser().get("/tickets").status_code == 401


def test_the_ticket_list_can_be_filtered_by_status(api, world, rc):
    add_ticket(rc, world.alice)

    alice = api.browser_of(world.alice)

    assert len(alice.get("/tickets?status=new").json()["items"]) == 1
    assert alice.get("/tickets?status=closed").json() == {"items": [], "total": 0}
    assert alice.get("/tickets?status=nonsense").status_code == 422


def test_someone_elses_ticket_does_not_exist_for_me(api, world, rc):
    number = add_ticket(rc, world.bob)

    assert api.browser_of(world.alice).get(f"/tickets/{number}").status_code == 404
    assert api.browser_of(world.bob).get(f"/tickets/{number}").status_code == 200


def test_the_requester_does_not_see_the_internal_notes_of_it(api, world, rc):
    number = add_ticket(rc, world.alice)
    dave = api.browser_of(world.dave)
    dave.post(f"/desk/tickets/{number}/notes", {"text": "Ghi chú nội bộ của IT"})

    seen = api.browser_of(world.alice).get(f"/tickets/{number}")

    assert "Ghi chú nội bộ" not in seen.text
    assert seen.json()["agent_summary_label"]


def test_the_approver_sees_the_request_with_the_count_and_the_unchanged_justification(
    api, world, rc, owner_session
):
    filed = file_access_request(rc, owner_session, world)
    owner = api.browser_of(world.owner)

    listing = owner.get("/approvals").json()
    detail = owner.get(f"/approvals/{filed.approval_number}").json()

    assert listing["pending_count"] == 1
    (item,) = listing["items"]
    assert item["approval_number"] == filed.approval_number
    assert item["justification"] == JUSTIFICATION
    assert item["requester_verification"] == "session"
    assert item["details"] == {
        "resource_code": "KD-HOPDONG",
        "resource_name": "Tài nguyên KD-HOPDONG",
    }
    assert detail["justification"] == JUSTIFICATION
    assert detail["ticket_summary_label"]
    assert detail["status"] == "pending"
    assert owner.get("/auth/me").json()["pending_approvals"] == 1


def test_nobody_else_sees_the_request(api, world, rc, owner_session):
    filed = file_access_request(rc, owner_session, world)

    for who in (world.alice, world.bob, world.carol):
        other = api.browser_of(who)
        assert other.get("/approvals").json() == {"items": [], "total": 0, "pending_count": 0}
        assert other.get(f"/approvals/{filed.approval_number}").status_code == 404
    assert api.browser().get("/approvals").status_code == 401


def test_approving_grants_the_access_resolves_the_ticket_and_tells_the_conversation(
    api, world, rc, owner_session
):
    filed = file_access_request(rc, owner_session, world)

    response = api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True, "note": "Đồng ý."}
    )

    assert response.status_code == 200
    assert response.json()["approval_status"] == "executed"
    assert response.json()["ticket_status"] == "resolved"
    owner_session.expire_all()
    assert owner_session.scalars(select(GroupMembership)).all()
    (event,) = owner_session.scalars(select(ConversationEvent)).all()
    assert event.kind == "approval_decided"
    assert event.payload["outcome"] == "executed"


def test_rejecting_ends_the_request_and_keeps_a_note(api, world, rc, owner_session):
    filed = file_access_request(rc, owner_session, world)

    response = api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision",
        {"approve": False, "note": "Không cần thiết"},
    )

    assert response.json()["approval_status"] == "rejected"
    assert response.json()["ticket_status"] == "rejected"
    owner_session.expire_all()
    assert owner_session.scalars(select(ApprovalRequest.decision_note)).one() == "Không cần thiết"
    assert not owner_session.scalars(select(GroupMembership)).all()


def test_someone_who_is_not_the_approver_cannot_decide_and_nothing_changes(
    api, world, rc, owner_session
):
    filed = file_access_request(rc, owner_session, world)

    answers = {
        who.code: api.browser_of(who).post(
            f"/approvals/{filed.approval_number}/decision", {"approve": True}
        )
        for who in (world.alice, world.bob, world.carol)
    }

    assert {who: answer.status_code for who, answer in answers.items()} == {
        world.alice.code: 404,
        world.bob.code: 404,
        world.carol.code: 404,
    }
    owner_session.expire_all()
    assert owner_session.scalars(select(ApprovalRequest.status)).one() == "pending"
    assert not owner_session.scalars(select(GroupMembership)).all()


def test_the_api_promises_the_note_length_the_service_takes(api, world, rc, owner_session):
    filed = file_access_request(rc, owner_session, world)
    owner = api.browser_of(world.owner)
    url = f"/approvals/{filed.approval_number}/decision"

    too_long = owner.post(url, {"approve": True, "note": "x" * 501})
    longest = owner.post(url, {"approve": True, "note": "x" * 500})

    assert too_long.status_code == 422
    assert too_long.json()["error"]["code"] == "invalid_request"
    assert longest.status_code == 200


def test_a_request_is_decided_once(api, world, rc, owner_session):
    filed = file_access_request(rc, owner_session, world)
    owner = api.browser_of(world.owner)
    owner.post(f"/approvals/{filed.approval_number}/decision", {"approve": True})

    again = owner.post(f"/approvals/{filed.approval_number}/decision", {"approve": False})

    assert again.status_code == 409
    assert again.json()["error"]["code"] == "approval_not_pending"


def test_deciding_an_unknown_number_is_not_found(api, world):
    response = api.browser_of(world.owner).post("/approvals/APR-999999/decision", {"approve": True})

    assert response.status_code == 404


def test_a_decision_needs_the_csrf_header(api, world, rc, owner_session):
    filed = file_access_request(rc, owner_session, world)
    owner = api.browser_of(world.owner)

    response = owner.http.post(
        f"/api/approvals/{filed.approval_number}/decision",
        json={"approve": True},
        headers={"X-Requested-With": ""},
    )

    assert response.status_code == 403
    owner_session.expire_all()
    assert (
        owner_session.scalars(
            select(Ticket.status).where(Ticket.number == filed.ticket_number)
        ).one()
        == "pending_approval"
    )


def test_a_stranger_learns_nothing_about_the_state_of_a_request(api, world, rc, owner_session):
    filed = file_access_request(rc, owner_session, world)
    pending = api.browser_of(world.bob).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True}
    )
    api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True}
    )

    decided = api.browser_of(world.bob).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": False}
    )
    unknown = api.browser_of(world.bob).post("/approvals/APR-999999/decision", {"approve": False})

    assert pending.status_code == decided.status_code == unknown.status_code == 404
    assert pending.json() == decided.json() == unknown.json()
    assert api.browser_of(world.bob).get(f"/approvals/{filed.approval_number}").status_code == 404


def test_the_requester_reopens_a_resolved_ticket(api, world, rc):
    number = add_resolved_ticket(rc, world.alice)

    response = api.browser_of(world.alice).post(
        f"/tickets/{number}/reopen", {"reason": "Vẫn chưa vào được"}
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "triaged"
    assert response.json()["reopen_count"] == 1
    seen = api.browser_of(world.alice).get(f"/tickets/{number}").json()
    reopened = [e for e in seen["events"] if e["event_type"] == "reopened"]
    assert [e["payload"] for e in reopened] == [{"reason": "Vẫn chưa vào được"}]


def test_someone_elses_ticket_cannot_be_reopened_and_looks_absent(api, world, rc):
    number = add_resolved_ticket(rc, world.bob)

    response = api.browser_of(world.alice).post(f"/tickets/{number}/reopen", {"reason": "Thử"})

    assert response.status_code == 404
    assert api.browser_of(world.bob).get(f"/tickets/{number}").json()["status"] == "resolved"


def test_a_ticket_that_is_not_resolved_answers_409(api, world, rc):
    number = add_ticket(rc, world.alice)

    response = api.browser_of(world.alice).post(f"/tickets/{number}/reopen", {"reason": "Thử"})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ticket_not_resolved"


def test_a_ticket_past_its_closing_deadline_answers_409(api, world, rc, frozen_clock):
    number = add_resolved_ticket(rc, world.alice)
    frozen_clock.advance(timedelta(days=10))

    response = api.browser_of(world.alice).post(f"/tickets/{number}/reopen", {"reason": "Thử"})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "reopen_window_closed"


def test_reopening_needs_a_login_a_reason_and_nothing_extra(api, world, rc):
    number = add_resolved_ticket(rc, world.alice)
    alice = api.browser_of(world.alice)

    assert api.browser().post(f"/tickets/{number}/reopen", {"reason": "Thử"}).status_code == 401
    assert alice.post(f"/tickets/{number}/reopen", {}).status_code == 422
    assert alice.post(f"/tickets/{number}/reopen", {"reason": ""}).status_code == 422
    assert alice.post(f"/tickets/{number}/reopen", {"reason": "x" * 301}).status_code == 422
    assert (
        alice.post(f"/tickets/{number}/reopen", {"reason": "Thử", "status": "closed"}).status_code
        == 422
    )
    assert alice.get(f"/tickets/{number}").json()["status"] == "resolved"


def test_reopening_needs_the_csrf_header(api, world, rc):
    number = add_resolved_ticket(rc, world.alice)
    alice = api.browser_of(world.alice)

    response = alice.http.post(
        f"/api/tickets/{number}/reopen", json={"reason": "Thử"}, headers={"X-Requested-With": ""}
    )

    assert response.status_code == 403
    assert alice.get(f"/tickets/{number}").json()["status"] == "resolved"


def test_a_resolved_ticket_shows_until_when_it_can_be_reopened(api, world, rc):
    number = add_resolved_ticket(rc, world.alice)  # frozen clock: Monday 15:00 Vietnam time

    detail = api.browser_of(world.alice).get(f"/tickets/{number}").json()

    # Monday 15:00 plus three working days of 9.5 hours ends on Thursday 15:00.
    assert detail["reopen_until"] == "2026-01-08T08:00:00Z"


def test_a_ticket_that_is_not_resolved_has_no_reopen_deadline(api, world, rc):
    number = add_ticket(rc, world.alice)

    detail = api.browser_of(world.alice).get(f"/tickets/{number}").json()

    assert detail["reopen_until"] is None


def test_the_reopen_deadline_goes_away_after_reopening(api, world, rc):
    number = add_resolved_ticket(rc, world.alice)
    alice = api.browser_of(world.alice)
    alice.post(f"/tickets/{number}/reopen", {"reason": "Vẫn lỗi"})

    assert alice.get(f"/tickets/{number}").json()["reopen_until"] is None


def test_a_closed_ticket_has_no_reopen_deadline(api, world, rc):
    number = add_resolved_ticket(rc, world.alice)
    staff = ActionContext(channel="portal", role="it_agent", actor_employee_id=world.dave.id)
    with rc.session_factory() as session:
        ticket = session.scalars(select(Ticket).where(Ticket.number == number)).one()
        transitions.change_status(session, staff, ticket, TicketStatus.CLOSED, clock=rc.clock)
        session.commit()

    detail = api.browser_of(world.alice).get(f"/tickets/{number}").json()

    assert (detail["status"], detail["reopen_until"]) == ("closed", None)


def my_numbers(browser, query: str) -> list[str]:
    response = browser.get(f"/tickets?{query}")
    assert response.status_code == 200
    return [row["number"] for row in response.json()["items"]]


def test_my_tickets_are_newest_first_until_a_sort_is_asked_for(api, world, rc, frozen_clock):
    first = add_ticket(rc, world.alice, subject="Bravo")
    frozen_clock.advance(timedelta(minutes=1))
    second = add_ticket(rc, world.alice, subject="alpha")
    alice = api.browser_of(world.alice)

    assert my_numbers(alice, "") == [second, first]
    assert my_numbers(alice, "order=asc") == [second, first]
    assert my_numbers(alice, "sort=subject") == [second, first]
    assert my_numbers(alice, "sort=subject&order=desc") == [first, second]
    assert my_numbers(alice, "sort=number") == [first, second]
    assert my_numbers(alice, "sort=number&order=desc") == [second, first]


def test_my_tickets_sort_stays_stable_across_pages_and_inside_my_own_tickets(api, world, rc):
    mine = [add_ticket(rc, world.alice) for _ in range(3)]
    add_ticket(rc, world.bob)
    alice = api.browser_of(world.alice)

    pages = [my_numbers(alice, f"sort=priority&limit=1&offset={offset}")[0] for offset in range(3)]

    assert pages == mine


def test_my_tickets_refuse_a_sort_key_that_only_the_desk_has(api, world, rc):
    add_ticket(rc, world.alice)
    alice = api.browser_of(world.alice)

    assert alice.get("/tickets?sort=sla_resolve_due").status_code == 422
    assert alice.get("/tickets?sort=requester_name").status_code == 422
    assert alice.get("/tickets?sort=priority&order=up").status_code == 422


def test_a_requester_never_learns_who_else_is_on_the_ticket(api, world, rc):
    number = add_ticket(rc, world.alice)
    api.browser_of(world.dave).post(f"/desk/tickets/{number}/claim", None)
    alice = api.browser_of(world.alice)

    row = alice.get("/tickets").json()["items"][0]
    detail = alice.get(f"/tickets/{number}").json()

    leaked = {"requester_code", "requester_name", "assignee_code", "assignee_name"}
    assert not leaked & row.keys()
    assert not leaked & detail.keys()


def test_the_requester_reads_the_rejection_reason_on_the_ticket_but_not_an_approval_note(
    api, world, rc, owner_session
):
    rejected = file_access_request(rc, owner_session, world)
    api.browser_of(world.owner).post(
        f"/approvals/{rejected.approval_number}/decision",
        {"approve": False, "note": "Không đúng phòng ban"},
    )
    approved = file_access_request(rc, owner_session, world, public_id="c-2")
    api.browser_of(world.owner).post(
        f"/approvals/{approved.approval_number}/decision",
        {"approve": True, "note": "Ghi chú riêng của người duyệt"},
    )
    alice = api.browser_of(world.alice)

    after_rejection = alice.get(f"/tickets/{rejected.ticket_number}").json()
    after_approval = alice.get(f"/tickets/{approved.ticket_number}")

    (decided,) = [e for e in after_rejection["events"] if e["event_type"] == "approval_decided"]
    assert decided["payload"]["rejection_reason"] == "Không đúng phòng ban"
    assert "Ghi chú riêng" not in after_approval.text
