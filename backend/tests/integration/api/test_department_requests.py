"""SV-04: a department head is told of the access requests of their people."""

from api_support import decide, file_access_request
from sqlalchemy import update

from helpdesk.models.itsm import ApprovalRequest

LIST = "/approvals/department"


def test_the_head_sees_who_asked_for_what_and_where_it_stands(api, rc, world, owner_session):
    # Alice is in KT, which Bob heads; the owner of the KD resource decides.
    filed = file_access_request(rc, owner_session, world)
    bob = api.browser_of(world.bob)
    assert bob.get("/auth/me").json()["department_pending"] == 1

    page = bob.get(LIST).json()

    assert page["total"] == 1
    (item,) = page["items"]
    assert item.pop("created_at")
    assert item == {
        "approval_number": filed.approval_number,
        "requester_code": "NV0001",
        "requester_name": world.alice.full_name,
        "resource_name": "Tài nguyên KD-HOPDONG",
        "approver_name": world.owner.full_name,
        "status": "pending",
    }
    # Informed, not entitled: the request itself stays with its approver.
    assert bob.get(f"/approvals/{filed.approval_number}").status_code == 404

    decide(api, world, filed.approval_number)

    assert bob.get(LIST).json()["items"][0]["status"] == "executed"
    assert bob.get("/auth/me").json()["department_pending"] == 0


def test_the_head_of_another_department_and_everyone_else_see_nothing(
    api, rc, world, owner_session
):
    file_access_request(rc, owner_session, world)

    carol = api.browser_of(world.carol)  # heads IT
    assert carol.get(LIST).json() == {"items": [], "total": 0}
    assert carol.get("/auth/me").json()["department_pending"] == 0
    for person in (world.alice, world.owner):
        browser = api.browser_of(person)
        assert browser.get(LIST).json() == {"items": [], "total": 0}
        assert browser.get("/auth/me").json()["department_pending"] is None
    assert api.browser().get(LIST).status_code == 401


def test_what_the_head_asked_for_or_decides_is_not_repeated_here(api, rc, world, owner_session):
    file_access_request(rc, owner_session, world, requester=world.bob)
    world.access.resources["KD-HOPDONG"].owner_employee_id = world.bob.id
    owner_session.commit()
    file_access_request(rc, owner_session, world, public_id="c-2")

    bob = api.browser_of(world.bob)

    assert bob.get(LIST).json()["total"] == 0
    me = bob.get("/auth/me").json()
    assert (me["pending_approvals"], me["department_pending"]) == (1, 0)


def test_a_catalogue_request_is_not_an_access_request(api, rc, world, owner_session):
    filed = file_access_request(rc, owner_session, world)
    owner_session.execute(
        update(ApprovalRequest)
        .where(ApprovalRequest.number == filed.approval_number)
        .values(action_type="fulfil_catalog_item")
    )
    owner_session.commit()

    assert api.browser_of(world.bob).get(LIST).json()["total"] == 0
