"""The approvals an approver decided, paging, and the reason a rejection needs (HO-013)."""

import pytest
from api_support import decide, file_access_request
from sqlalchemy import select

from helpdesk.models.itsm import ApprovalRequest


def test_the_pending_list_names_the_kind_and_the_ticket_subject(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)

    (item,) = api.browser_of(world.owner).get("/approvals").json()["items"]

    assert item["action_type"] == "grant_access"
    assert item["status"] == "pending"
    assert item["ticket_subject"]
    assert item["details"].get("resource_code") == "KD-HOPDONG"
    assert "action_type" not in item["details"]
    assert item["ticket_number"] == filed.ticket_number


def test_decided_requests_are_listed_by_status_and_pending_stays_the_default(
    api, world, owner_session, rc
):
    first = file_access_request(rc, owner_session, world, public_id="c-1")
    decide(api, world, first.approval_number, approve=False)
    second = file_access_request(rc, owner_session, world, public_id="c-2")
    owner = api.browser_of(world.owner)

    default = owner.get("/approvals").json()
    history = owner.get("/approvals?status=executed&status=rejected").json()
    rejected = owner.get("/approvals?status=rejected").json()
    executed = owner.get("/approvals?status=executed").json()

    assert [i["approval_number"] for i in default["items"]] == [second.approval_number]
    assert default["pending_count"] == 1
    assert [i["approval_number"] for i in history["items"]] == [first.approval_number]
    assert history["items"][0]["status"] == "rejected"
    assert history["pending_count"] == 1  # the badge counts waiting requests whatever the filter
    assert [i["approval_number"] for i in rejected["items"]] == [first.approval_number]
    assert executed["items"] == []


def test_history_comes_newest_first_and_pending_oldest_first(api, world, owner_session, rc):
    first = file_access_request(rc, owner_session, world, public_id="c-1")
    second = file_access_request(rc, owner_session, world, public_id="c-2", requester=world.bob)
    owner = api.browser_of(world.owner)

    waiting = owner.get("/approvals?status=pending").json()["items"]
    assert [i["approval_number"] for i in waiting] == [
        first.approval_number,
        second.approval_number,
    ]
    decide(api, world, first.approval_number, approve=False)
    decide(api, world, second.approval_number, approve=False)

    history = owner.get("/approvals?status=rejected").json()["items"]
    assert [i["approval_number"] for i in history] == [
        second.approval_number,
        first.approval_number,
    ]


def test_only_the_approver_sees_the_history(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    decide(api, world, filed.approval_number)

    for who in (world.alice, world.bob, world.carol, world.dave):
        other = api.browser_of(who).get("/approvals?status=executed&status=rejected&status=pending")
        assert other.json() == {"items": [], "total": 0, "pending_count": 0}
    assert api.browser().get("/approvals?status=executed").status_code == 401


def test_an_unknown_approval_status_is_rejected(api, world):
    assert api.browser_of(world.owner).get("/approvals?status=nonsense").status_code == 422


def reject_requests(api, world, owner_session, rc, count: int) -> list[str]:
    numbers = []
    for n in range(count):
        filed = file_access_request(rc, owner_session, world, public_id=f"c-{n}")
        decide(api, world, filed.approval_number, approve=False)
        numbers.append(filed.approval_number)
    return numbers


def test_the_approval_history_is_paged_with_a_total(api, world, owner_session, rc):
    numbers = reject_requests(api, world, owner_session, rc, 3)
    owner = api.browser_of(world.owner)

    first = owner.get("/approvals?status=rejected&limit=2").json()
    second = owner.get("/approvals?status=rejected&limit=2&offset=2").json()
    beyond = owner.get("/approvals?status=rejected&limit=2&offset=4").json()

    assert first["total"] == second["total"] == beyond["total"] == 3
    assert [i["approval_number"] for i in first["items"]] == numbers[::-1][:2]
    assert [i["approval_number"] for i in second["items"]] == numbers[::-1][2:]
    assert beyond["items"] == []


def test_the_total_follows_the_status_filter_and_not_the_page(api, world, owner_session, rc):
    reject_requests(api, world, owner_session, rc, 2)
    waiting = file_access_request(rc, owner_session, world, public_id="c-9")
    owner = api.browser_of(world.owner)

    default = owner.get("/approvals?limit=1").json()
    rejected = owner.get("/approvals?status=rejected&limit=1").json()
    everything = owner.get("/approvals?status=rejected&status=pending&limit=1").json()

    assert default["total"] == 1
    assert [i["approval_number"] for i in default["items"]] == [waiting.approval_number]
    assert rejected["total"] == 2
    assert everything["total"] == 3
    assert everything["pending_count"] == 1


def test_a_stranger_gets_a_zero_total(api, world, owner_session, rc):
    reject_requests(api, world, owner_session, rc, 1)

    page = api.browser_of(world.alice).get("/approvals?status=rejected").json()

    assert page == {"items": [], "total": 0, "pending_count": 0}


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1", "limit=x"])
def test_approval_page_parameters_are_bounded(api, world, query):
    assert api.browser_of(world.owner).get(f"/approvals?{query}").status_code == 422


@pytest.mark.parametrize("note", [None, "", "   \n\t "])
def test_a_rejection_without_a_reason_is_refused_and_the_request_stays_pending(
    api, world, owner_session, rc, note
):
    filed = file_access_request(rc, owner_session, world)
    body = {"approve": False} if note is None else {"approve": False, "note": note}

    response = api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", body
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_rejection_reason"
    owner_session.expire_all()
    assert owner_session.scalars(select(ApprovalRequest.status)).one() == "pending"


def test_a_rejection_with_a_reason_is_accepted(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)

    response = decide(api, world, filed.approval_number, approve=False)

    assert response.status_code == 200


def test_an_approval_needs_no_reason(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)

    response = api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True}
    )

    assert response.status_code == 200


def test_a_stranger_rejecting_without_a_reason_still_sees_not_found(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)

    response = api.browser_of(world.alice).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": False}
    )

    assert response.status_code == 404
