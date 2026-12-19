from datetime import timedelta

import pytest
from api_support import ORIGIN, PASSWORD, give_account, username_of
from sqlalchemy import select

from helpdesk.api.security import CSRF_HEADER, SESSION_COOKIE
from helpdesk.models.audit import AuditLog
from helpdesk.models.org import Account

NEW_PASSWORD = "Mat-khau-moi-an-toan-2"


def audit_texts(owner_session) -> str:
    owner_session.expire_all()
    rows = owner_session.scalars(select(AuditLog)).all()
    return " ".join(str(row.details) for row in rows)


def test_login_returns_the_person_and_sets_a_http_only_lax_cookie(api, world):
    browser = api.browser()

    response = browser.login(world.alice)

    assert response.status_code == 200
    assert response.json()["employee_code"] == world.alice.code
    assert response.json()["is_it_staff"] is False
    cookie = response.headers["set-cookie"].lower()
    assert f"{SESSION_COOKIE}=" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert browser.get("/auth/me").json()["full_name"] == world.alice.full_name


def test_a_wrong_password_and_an_unknown_user_get_the_same_answer(api, world):
    browser = api.browser()

    wrong = browser.login(world.alice, "sai-mat-khau")
    unknown = browser.http.post(
        "/api/auth/login", json={"username": "khong-ton-tai", "password": PASSWORD}
    )

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert SESSION_COOKIE not in wrong.headers.get("set-cookie", "")


def test_five_wrong_passwords_lock_the_account_for_fifteen_minutes(api, world, frozen_clock):
    browser = api.browser()
    for _ in range(4):
        assert browser.login(world.alice, "sai").json()["error"]["code"] == "invalid_credentials"

    fifth = browser.login(world.alice, "sai")
    right_while_locked = browser.login(world.alice)

    assert fifth.status_code == 403
    assert fifth.json()["error"]["code"] == "account_locked"
    assert right_while_locked.json()["error"]["code"] == "account_locked"
    frozen_clock.advance(timedelta(minutes=16))
    assert browser.login(world.alice).status_code == 200


def test_a_locked_account_is_not_revealed_to_a_wrong_password(api, world, owner_session):
    give_account(owner_session, world.alice, status="locked", lock_reason="security_hold")
    owner_session.commit()

    answer = api.browser().login(world.alice, "sai")

    assert answer.json()["error"]["code"] == "invalid_credentials"
    assert api.browser().login(world.alice).json()["error"]["code"] == "account_locked"


def test_a_disabled_account_cannot_log_in(api, world, owner_session):
    give_account(owner_session, world.alice, status="disabled")
    owner_session.commit()

    assert api.browser().login(world.alice).json()["error"]["code"] == "account_disabled"


def test_the_password_and_the_typed_username_stay_out_of_the_audit_log(api, world, owner_session):
    browser = api.browser()
    browser.http.post("/api/auth/login", json={"username": "secret-typed-name", "password": "x"})
    browser.login(world.alice, "wrong-secret-password")
    browser.login(world.alice)

    text = audit_texts(owner_session)

    assert "wrong-secret-password" not in text
    assert PASSWORD not in text
    assert "secret-typed-name" not in text


def test_a_validation_error_does_not_echo_the_rejected_input(api, world):
    response = api.browser().http.post(
        "/api/auth/login", json={"username": "someone", "password": "p" * 500}
    )

    assert response.status_code == 422
    assert "p" * 50 not in response.text


def test_a_forged_or_altered_session_cookie_is_not_a_login(api, world):
    browser = api.browser()
    browser.login(world.alice)
    good = browser.http.cookies[SESSION_COOKIE]

    browser.http.cookies.clear()
    browser.http.cookies.set(SESSION_COOKIE, good[:-3] + "xyz")

    assert browser.get("/auth/me").status_code == 401
    assert api.browser().get("/auth/me").status_code == 401


def test_logout_drops_the_cookie(api, world):
    browser = api.browser_of(world.alice)

    response = browser.post("/auth/logout")

    assert response.status_code == 204
    assert browser.get("/auth/me").status_code == 401


def test_a_session_ends_when_the_password_is_reset_behind_it(api, world, owner_session, rc):
    browser = api.browser_of(world.alice)
    account = owner_session.scalars(
        select(Account).where(Account.employee_id == world.alice.id)
    ).one()
    account.password_changed_at = rc.clock.now() + timedelta(seconds=5)
    owner_session.commit()

    assert browser.get("/auth/me").status_code == 401


def test_a_session_ends_when_the_account_gets_locked(api, world, owner_session):
    browser = api.browser_of(world.alice)
    give_account(owner_session, world.alice, status="locked", lock_reason="security_hold")
    owner_session.commit()

    assert browser.get("/auth/me").status_code == 401


def test_a_pending_password_change_blocks_everything_else(api, world, owner_session):
    give_account(owner_session, world.alice, must_change_password=True)
    owner_session.commit()
    browser = api.browser_of(world.alice)

    assert browser.get("/auth/me").json()["must_change_password"] is True
    for path in ("/tickets", "/approvals", "/conversations"):
        blocked = browser.get(path)
        assert blocked.status_code == 403, path
        assert blocked.json()["error"]["code"] == "password_change_required"
    assert browser.post("/conversations").json()["error"]["code"] == "password_change_required"


def test_changing_the_password_clears_the_flag_and_keeps_the_session(api, world, owner_session):
    give_account(owner_session, world.alice, must_change_password=True)
    owner_session.commit()
    browser = api.browser_of(world.alice)

    response = browser.post(
        "/auth/change-password", {"current_password": PASSWORD, "new_password": NEW_PASSWORD}
    )

    assert response.status_code == 200
    assert response.json()["must_change_password"] is False
    assert browser.get("/tickets").status_code == 200
    assert api.browser().login(world.alice).status_code == 401
    assert api.browser().login(world.alice, NEW_PASSWORD).status_code == 200


@pytest.mark.parametrize(
    ("current", "new", "status", "code"),
    [
        ("wrong-current", NEW_PASSWORD, 403, "wrong_current_password"),
        (PASSWORD, "short", 422, "weak_password"),
        (PASSWORD, PASSWORD, 422, "weak_password"),
        (PASSWORD, "xx-nv0001-xxxxxxx", 422, "weak_password"),
    ],
)
def test_a_bad_password_change_is_refused(api, world, current, new, status, code):
    browser = api.browser_of(world.alice)

    response = browser.post(
        "/auth/change-password", {"current_password": current, "new_password": new}
    )

    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert api.browser().login(world.alice).status_code == 200


def test_wrong_current_passwords_in_a_row_lock_the_account(api, world):
    browser = api.browser_of(world.alice)
    for _ in range(5):
        browser.post(
            "/auth/change-password",
            {"current_password": "sai", "new_password": NEW_PASSWORD},
        )

    assert api.browser().login(world.alice).json()["error"]["code"] == "account_locked"


def test_demo_accounts_and_quick_login_work_in_demo_mode(api, world):
    browser = api.browser()

    listing = browser.get("/auth/demo-accounts")
    quick = browser.post("/auth/demo-login", {"employee_code": world.carol.code.lower()})

    assert listing.status_code == 200
    assert quick.status_code == 200
    assert quick.json()["is_it_staff"] is True
    assert browser.get("/auth/me").json()["employee_code"] == world.carol.code


def test_quick_login_cannot_enter_a_locked_account(api, world, owner_session):
    give_account(owner_session, world.alice, status="locked", lock_reason="failed_logins")
    owner_session.commit()

    response = api.browser().post("/auth/demo-login", {"employee_code": world.alice.code})

    assert response.json()["error"]["code"] == "account_locked"


def test_demo_endpoints_do_not_exist_outside_demo_mode(rc, world):
    from api_support import build_harness

    browser = build_harness(rc, demo_mode=False).browser()

    assert browser.get("/auth/demo-accounts").status_code == 404
    assert browser.post("/auth/demo-login", {"employee_code": world.alice.code}).status_code == 404


def test_a_change_without_the_custom_header_is_refused_as_csrf(api, world):
    browser = api.browser()

    response = browser.http.post(
        "/api/auth/login",
        json={"username": username_of(world.alice), "password": PASSWORD},
        headers={CSRF_HEADER: ""},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_header_missing"
    assert browser.get("/auth/me").status_code == 401


def test_a_change_from_a_foreign_origin_is_refused_even_with_the_header(api, world):
    response = api.browser().http.post(
        "/api/auth/login",
        json={"username": username_of(world.alice), "password": PASSWORD},
        headers={"Origin": "https://evil.example"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_origin_refused"


def test_a_change_from_the_configured_origin_is_accepted(api, world):
    response = api.browser().http.post(
        "/api/auth/login",
        json={"username": username_of(world.alice), "password": PASSWORD},
        headers={"Origin": ORIGIN},
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ORIGIN


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/auth/login", {"username": "an\x00", "password": "x"}),
        ("/auth/demo-login", {"employee_code": "NV\x000001"}),
    ],
)
def test_a_control_character_in_a_login_is_a_bad_request_not_a_server_error(api, world, path, body):
    assert api.browser().post(path, body).status_code == 422
