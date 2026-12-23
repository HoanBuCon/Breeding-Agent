"""SV-05, SV-09..11 over HTTP: who may call, what the client is told, sessions that end."""

import pytest
from access_rows import memberships_of
from api_support import PASSWORD, build_harness
from people_rows import build_people_world
from sqlalchemy import delete, select

from helpdesk.models.org import DeviceMessage, RegisteredDevice
from helpdesk.services.identity.accounts import TEMP_PASSWORD_PREFIX


@pytest.fixture
def pw(owner_session):
    return build_people_world(owner_session)


@pytest.fixture
def world(pw):
    """The ``api`` fixture builds its own company otherwise."""
    return pw


def test_me_says_who_has_a_people_page(api, pw):
    assert api.browser_of(pw.hr).get("/auth/me").json()["can_manage_people"] is True
    assert api.browser_of(pw.bob).get("/auth/me").json()["can_manage_people"] is True
    assert api.browser_of(pw.alice).get("/auth/me").json()["can_manage_people"] is False


def test_a_head_with_nobody_to_act_on_has_no_people_page(api, pw):
    # carol heads IT, whose staff are not handled here
    assert api.browser_of(pw.carol).get("/auth/me").json()["can_manage_people"] is False
    assert api.browser_of(pw.carol).get("/people").json() == {"items": [], "total": 0}


def test_the_list_is_for_people_managers(api, pw):
    assert api.browser_of(pw.alice).get("/people").status_code == 403
    assert api.browser_of(pw.alice).get("/people/departments").status_code == 403
    assert api.browser().get("/people").status_code == 401
    hr = api.browser_of(pw.hr)
    assert hr.get("/people", params={"q": "0001"}).json()["total"] == 1
    assert {"code": "NS", "name": "Nhân sự"} in hr.get("/people/departments").json()


def test_onboarding_answers_without_the_password_and_the_new_person_logs_in(api, pw, owner_session):
    done = api.browser_of(pw.hr).post("/people/NV0302/onboard")

    assert done.status_code == 200, done.text
    assert done.json()["delivered_to"] == "phone"
    (message,) = owner_session.scalars(select(DeviceMessage.body))
    password = message.removeprefix(TEMP_PASSWORD_PREFIX).split("\n")[0]
    assert password not in done.text
    login = api.browser().login(pw.newcomer, password)
    assert (login.status_code, login.json()["must_change_password"]) == (200, True)
    assert api.browser_of(pw.hr).post("/people/NV0302/onboard").status_code == 409


def test_a_session_open_before_offboarding_stops_working(api, pw):
    alice = api.browser_of(pw.alice)
    assert alice.get("/access/mine").status_code == 200

    assert api.browser_of(pw.hr).post("/people/NV0001/offboard").status_code == 200

    assert alice.get("/access/mine").status_code == 401
    assert alice.get("/auth/me").status_code == 401
    assert api.browser().login(pw.alice, PASSWORD).status_code == 403


def test_a_refused_operation_is_403_and_changes_nothing(api, pw, owner_session):
    before = len(memberships_of(owner_session, pw.alice))
    refused = api.browser_of(pw.carol).post("/people/NV0001/offboard")

    assert (refused.status_code, refused.json()["error"]["code"]) == (403, "jml_not_allowed")
    assert len(memberships_of(owner_session, pw.alice)) == before
    assert api.browser().post("/people/NV0001/offboard").status_code == 401


@pytest.mark.parametrize("text", ["%00", "a%09b", "x" * 101])
def test_a_search_text_the_database_cannot_take_is_refused(api, pw, text):
    assert api.browser_of(pw.hr).get(f"/people?q={text}").status_code == 422


@pytest.mark.parametrize("code", ["NV%000001", "N" * 21])
def test_an_employee_code_in_the_path_is_checked(api, pw, code):
    refused = api.browser_of(pw.hr).post(f"/people/{code}/offboard")

    assert (refused.status_code, refused.json()["error"]["code"]) == (422, "invalid_request")


def test_a_transfer_needs_a_department(api, pw):
    hr = api.browser_of(pw.hr)
    assert hr.post("/people/NV0001/transfer", {}).status_code == 422
    nul = {"department_code": "N\x00"}
    assert hr.post("/people/NV0001/transfer", nul).status_code == 422
    moved = hr.post("/people/NV0001/transfer", {"department_code": "NS"})
    assert moved.json()["to_department"] == "NS"


def test_a_person_gives_up_their_own_access(api, pw):
    alice = api.browser_of(pw.alice)
    mine = {row["group_code"]: row for row in alice.get("/access/mine").json()}
    assert mine["GRP-RES-KD-BAOGIA"]["resource_code"] == "KD-BAOGIA"
    assert mine["GRP-KT-ALL"]["removable"] is False

    gone = alice.post("/access/KD-BAOGIA/revoke")

    assert gone.json()["resource_code"] == "KD-BAOGIA"
    assert gone.json()["ticket_number"].startswith("REQ-")
    assert alice.post("/access/KD-BAOGIA/revoke").status_code == 409
    assert alice.post("/access/CHUNG/revoke").status_code == 409
    assert api.browser().post("/access/CHUNG/revoke").status_code == 401


def test_a_number_is_refused_for_somebody_who_already_has_a_device(api, pw, owner_session):
    refused = api.browser_of(pw.hr).post("/people/NV0302/onboard", {"phone_number": "0912345678"})

    assert refused.json()["error"]["code"] == "device_already_registered"
    assert list(owner_session.scalars(select(DeviceMessage))) == []
    device = owner_session.scalars(
        select(RegisteredDevice).where(RegisteredDevice.employee_id == pw.newcomer.id)
    ).one()
    assert device.address == "0900000302"


def test_outside_demo_mode_a_new_phone_has_no_simulated_page(rc, pw, owner_session):
    owner_session.execute(
        delete(RegisteredDevice).where(RegisteredDevice.employee_id == pw.newcomer.id)
    )
    owner_session.commit()
    hr = build_harness(rc, demo_mode=False).browser_of(pw.hr)

    done = hr.post("/people/NV0302/onboard", {"phone_number": "0912345678"})

    assert done.status_code == 200, done.text
    device = owner_session.scalars(
        select(RegisteredDevice).where(RegisteredDevice.employee_id == pw.newcomer.id)
    ).one()
    assert (device.address, device.phone_token_hash) == ("+84 912 345 678", None)
