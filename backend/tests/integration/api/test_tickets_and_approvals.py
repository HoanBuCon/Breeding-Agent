from datetime import timedelta

from api_support import JUSTIFICATION, add_resolved_ticket, add_ticket, file_access_request
from sqlalchemy import select

from helpdesk.models.access import GroupMembership
from helpdesk.models.conversations import ConversationEvent
from helpdesk.models.itsm import ApprovalRequest


def test_a_person_sees_and_reopens_only_their_own_tickets(api, world, rc):
    mine = add_ticket(rc, world.alice)
    theirs = add_resolved_ticket(rc, world.bob)
    alice = api.browser_of(world.alice)

    listing = alice.get("/tickets")

    assert [row["number"] for row in listing.json()["items"]] == [mine]
    assert api.browser().get("/tickets").status_code == 401
    assert alice.get(f"/tickets/{theirs}").status_code == 404
    assert alice.post(f"/tickets/{theirs}/reopen", {"reason": "Thử"}).status_code == 404
    refused = alice.post(f"/tickets/{mine}/reopen", {"reason": "Thử"})
    assert (refused.status_code, refused.json()["error"]["code"]) == (409, "ticket_not_resolved")
    assert api.browser_of(world.bob).get(f"/tickets/{theirs}").json()["status"] == "resolved"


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
    assert (item["action_type"], item["status"]) == ("grant_access", "pending")
    assert item["ticket_number"] == filed.ticket_number
    assert item["ticket_subject"]
    assert item["details"] == {
        "resource_code": "KD-HOPDONG",
        "resource_name": "Tài nguyên KD-HOPDONG",
    }
    assert detail["justification"] == JUSTIFICATION
    assert detail["ticket_summary_label"]
    assert detail["status"] == "pending"
    assert owner.get("/auth/me").json()["pending_approvals"] == 1


def test_only_the_approver_sees_or_decides_a_request(api, world, rc, owner_session):
    filed = file_access_request(rc, owner_session, world)
    url = f"/approvals/{filed.approval_number}"

    for who in (world.alice, world.bob, world.carol):
        other = api.browser_of(who)
        assert other.get("/approvals?status=pending&status=executed").json() == {
            "items": [],
            "total": 0,
            "pending_count": 0,
        }
        assert other.get(url).status_code == 404
        refused = other.post(f"{url}/decision", {"approve": True})
        unknown = other.post("/approvals/APR-999999/decision", {"approve": True})
        assert refused.status_code == unknown.status_code == 404
        assert refused.json() == unknown.json()
    assert api.browser().get("/approvals").status_code == 401
    owner_session.expire_all()
    assert owner_session.scalars(select(ApprovalRequest.status)).one() == "pending"
    assert not owner_session.scalars(select(GroupMembership)).all()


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


def test_a_resolved_ticket_shows_until_when_it_can_be_reopened(api, world, rc):
    number = add_resolved_ticket(rc, world.alice)  # frozen clock: Monday 15:00 Vietnam time
    alice = api.browser_of(world.alice)

    detail = alice.get(f"/tickets/{number}").json()

    # Monday 15:00 plus three working days of 9.5 hours ends on Thursday 15:00.
    assert detail["reopen_until"] == "2026-01-08T08:00:00Z"
    alice.post(f"/tickets/{number}/reopen", {"reason": "Vẫn lỗi"})
    assert alice.get(f"/tickets/{number}").json()["reopen_until"] is None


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

    assert alice.get("/tickets?sort=requester_name").status_code == 422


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
