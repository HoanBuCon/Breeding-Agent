"""The approvals an approver decided, paging, and the reason a rejection needs (HO-013)."""

from api_support import decide, file_access_request
from sqlalchemy import select

from helpdesk.models.itsm import ApprovalRequest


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


def test_history_is_newest_first_pending_oldest_first_and_paged_with_a_total(
    api, world, owner_session, rc
):
    filed = [
        file_access_request(rc, owner_session, world, public_id="c-1").approval_number,
        file_access_request(
            rc, owner_session, world, public_id="c-2", requester=world.bob
        ).approval_number,
    ]
    owner = api.browser_of(world.owner)
    waiting = owner.get("/approvals?status=pending").json()["items"]
    for number in filed:
        decide(api, world, number, approve=False)

    first = owner.get("/approvals?status=rejected&limit=1").json()
    second = owner.get("/approvals?status=rejected&limit=1&offset=1").json()

    assert [i["approval_number"] for i in waiting] == filed
    assert first["total"] == second["total"] == 2
    assert [i["approval_number"] for i in first["items"] + second["items"]] == filed[::-1]


def test_a_rejection_without_a_reason_is_refused_and_a_stranger_still_sees_not_found(
    api, world, owner_session, rc
):
    filed = file_access_request(rc, owner_session, world)
    url = f"/approvals/{filed.approval_number}/decision"

    response = api.browser_of(world.owner).post(url, {"approve": False, "note": "   \n\t "})
    stranger = api.browser_of(world.alice).post(url, {"approve": False})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_rejection_reason"
    assert stranger.status_code == 404
    owner_session.expire_all()
    assert owner_session.scalars(select(ApprovalRequest.status)).one() == "pending"
