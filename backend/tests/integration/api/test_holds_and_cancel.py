"""FR-ACC-03 and FR-TKT-02 over HTTP: who may call, and what the client is told."""

from api_support import PASSWORD, add_phone, add_ticket, give_account
from sqlalchemy import select

from helpdesk.models.audit import AuditLog

LIST = "/desk/locked-accounts"
RELEASE = f"{LIST}/NV0001/unlock"
NOTE = {
    "verification_note": "Đã gặp trực tiếp và đối chiếu thẻ nhân viên.",
    "reset_password": False,
}


def hold(owner_session, world):
    give_account(owner_session, world.alice, status="locked", lock_reason="security_hold")
    owner_session.commit()


def test_a_released_person_logs_in_and_a_session_from_before_the_lock_has_ended(
    api, world, owner_session
):
    old_session = api.browser_of(world.alice)
    assert old_session.get("/tickets").status_code == 200
    hold(owner_session, world)
    admin = api.browser_of(world.carol)
    assert api.browser().login(world.alice).status_code == 403
    assert admin.get(LIST).json()["total"] == 1

    released = admin.post(RELEASE, NOTE)

    assert released.json() == {
        "status": "done",
        "employee_code": "NV0001",
        "account_status": "active",
        "ticket_number": None,
    }
    assert api.browser().login(world.alice, PASSWORD).status_code == 200
    assert old_session.get("/tickets").status_code == 401
    assert admin.get(LIST).json() == {"items": [], "total": 0}
    assert admin.post(RELEASE, NOTE).status_code == 409


def test_after_a_reset_the_old_password_no_longer_works(api, rc, world, owner_session):
    add_phone(owner_session, world.alice, secret="s", registered_at=rc.clock.now())
    hold(owner_session, world)
    admin = api.browser_of(world.carol)
    assert admin.get(LIST).json()["items"][0]["has_device"] is True

    released = admin.post(RELEASE, {**NOTE, "reset_password": True})

    assert released.json() == {
        "status": "done",
        "employee_code": "NV0001",
        "account_status": "active",
        "ticket_number": None,
    }
    assert api.browser().login(world.alice, PASSWORD).status_code == 401


def test_an_it_agent_neither_lists_nor_releases_and_the_attempt_is_audited(
    api, world, owner_session
):
    hold(owner_session, world)
    agent = api.browser_of(world.dave)

    assert agent.get(LIST).status_code == 403
    assert agent.post(RELEASE, NOTE).status_code == 403

    owner_session.expire_all()
    (row,) = owner_session.scalars(
        select(AuditLog).where(AuditLog.action == "account.release_security_hold")
    )
    assert (row.outcome, row.actor_id) == ("denied", world.dave.id)


def test_an_employee_and_a_visitor_are_refused(api, world, owner_session):
    hold(owner_session, world)

    assert api.browser_of(world.bob).post(RELEASE, NOTE).status_code == 403
    assert api.browser().post(RELEASE, NOTE).status_code == 401


def test_a_release_without_a_note_is_rejected(api, world, owner_session):
    hold(owner_session, world)

    assert api.browser_of(world.carol).post(RELEASE, {}).status_code == 422


def test_the_client_is_told_whether_the_ticket_can_be_cancelled(api, rc, world):
    number = add_ticket(rc, world.alice)
    alice = api.browser_of(world.alice)
    assert alice.get(f"/tickets/{number}").json()["can_cancel"] is True
    assert api.browser_of(world.bob).post(f"/tickets/{number}/cancel").status_code == 404

    cancelled = alice.post(f"/tickets/{number}/cancel")

    assert cancelled.json()["status"] == "cancelled"
    assert alice.get(f"/tickets/{number}").json()["can_cancel"] is False
    assert alice.post(f"/tickets/{number}/cancel").status_code == 409
