import re
from datetime import timedelta

import pytest
from api_support import PASSWORD, give_account, username_of
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError

from helpdesk.api.security import CLIENT_COOKIE
from helpdesk.core.db import lock_source_quota
from helpdesk.core.rng import SeededRng
from helpdesk.models.audit import AuditLog
from helpdesk.services.conversation import conversations as conversation_service
from helpdesk.services.identity import authentication

ATTACKER_IP = "203.0.113.77"


def wrong_login(browser, name="nobody"):
    return browser.http.post("/api/auth/login", json={"username": name, "password": "x"})


def test_a_client_cookie_the_server_did_not_sign_is_replaced(api, world):
    browser = api.browser()
    browser.http.cookies.set(CLIENT_COOKIE, "made-up-by-the-client")

    response = browser.post("/conversations")

    assert response.status_code == 201
    issued = response.headers["set-cookie"]
    assert f"{CLIENT_COOKIE}=" in issued
    assert "made-up-by-the-client" not in issued


def test_a_signed_client_cookie_is_kept_between_requests(api, world):
    browser = api.browser()
    first = browser.post("/conversations")
    second = browser.post("/conversations")

    assert CLIENT_COOKIE in first.headers["set-cookie"]
    assert CLIENT_COOKIE not in second.headers.get("set-cookie", "")


def test_throwing_the_cookies_away_does_not_beat_the_network_ceiling(api, world, frozen_clock):
    limit = conversation_service.ANONYMOUS_CONVERSATIONS_PER_NETWORK
    for _ in range(limit):
        assert api.browser(ATTACKER_IP).post("/conversations").status_code == 201

    refused = api.browser(ATTACKER_IP).post("/conversations")

    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "conversation_rate_limited"
    assert api.browser("198.51.100.5").post("/conversations").status_code == 201
    frozen_clock.advance(timedelta(hours=1, minutes=1))
    assert api.browser(ATTACKER_IP).post("/conversations").status_code == 201


def test_logged_in_people_are_not_held_by_the_anonymous_ceiling(api, world):
    for _ in range(conversation_service.ANONYMOUS_CONVERSATIONS_PER_NETWORK):
        api.browser(ATTACKER_IP).post("/conversations")

    assert api.browser_of(world.alice).post("/conversations").status_code == 201


def test_twenty_wrong_logins_from_a_network_block_the_next_one_even_with_the_right_password(
    api, world, frozen_clock
):
    for number in range(authentication.LOGIN_FAILURES_PER_NETWORK):
        assert wrong_login(api.browser(ATTACKER_IP), f"nobody{number}").status_code == 401

    blocked = api.browser(ATTACKER_IP).login(world.alice)

    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "too_many_attempts"
    assert api.browser("198.51.100.5").login(world.alice).status_code == 200
    frozen_clock.advance(authentication.LOGIN_FAILURE_WINDOW + timedelta(seconds=1))
    assert api.browser(ATTACKER_IP).login(world.alice).status_code == 200


def test_fewer_wrong_logins_do_not_block_anyone(api, world):
    for number in range(authentication.LOGIN_FAILURES_PER_NETWORK - 1):
        wrong_login(api.browser(ATTACKER_IP), f"nobody{number}")

    assert api.browser(ATTACKER_IP).login(world.alice).status_code == 200


def test_being_blocked_is_audited_and_does_not_extend_the_block(
    api, world, frozen_clock, owner_session
):
    for number in range(authentication.LOGIN_FAILURES_PER_NETWORK):
        wrong_login(api.browser(ATTACKER_IP), f"nobody{number}")
    frozen_clock.advance(timedelta(minutes=10))
    refusals = authentication.LOGIN_FAILURES_PER_NETWORK + 1
    for _ in range(refusals):
        api.browser(ATTACKER_IP).login(world.alice)

    owner_session.expire_all()
    rows = owner_session.scalars(select(AuditLog).where(AuditLog.action == "auth.login")).all()
    assert sum(r.details["result"] == "too_many_attempts" for r in rows) == refusals
    assert all(r.outcome == "denied" for r in rows)
    # The guesses are now older than the window, the refusals are not: only guesses count.
    frozen_clock.advance(timedelta(minutes=6))
    assert api.browser(ATTACKER_IP).login(world.alice).status_code == 200


def test_the_audit_log_holds_a_keyed_hash_of_the_network_never_the_address(
    api, world, owner_session
):
    api.browser(ATTACKER_IP).login(world.alice)
    api.browser(ATTACKER_IP).post("/conversations")

    owner_session.expire_all()
    text = " ".join(str(r.details) for r in owner_session.scalars(select(AuditLog)))

    assert "203.0.113" not in text
    network = owner_session.scalars(
        select(AuditLog.details["network"].astext).where(AuditLog.action == "auth.login")
    ).one()
    assert re.fullmatch(r"[0-9a-f]{64}", network)


def test_every_response_carries_its_own_request_id(api, world):
    browser = api.browser()

    ids = {browser.get("/health").headers["x-request-id"] for _ in range(3)}
    stream_less = browser.get("/auth/me")

    assert len(ids) == 3
    assert all(re.fullmatch(r"[0-9a-f]{32}", value) for value in ids)
    assert stream_less.status_code == 401
    assert "x-request-id" in stream_less.headers


def test_quick_login_only_opens_the_demo_personas(api, world, owner_session):
    give_account(owner_session, world.dave)
    owner_session.commit()
    assert world.dave.code == "NV0201"

    not_a_persona = api.browser().post("/auth/demo-login", {"employee_code": world.dave.code})
    unknown = api.browser().post("/auth/demo-login", {"employee_code": "NV9999"})
    persona = api.browser().post("/auth/demo-login", {"employee_code": "nv0001"})

    assert not_a_persona.status_code == unknown.status_code == 404
    assert persona.status_code == 200
    assert api.browser().login(world.dave).status_code == 200
    assert username_of(world.dave) and PASSWORD


def test_a_last_event_id_that_is_not_ascii_digits_is_ignored(api, world):
    browser = api.browser()
    public_id = browser.post("/conversations").json()["public_id"]

    for value in ("\u00b2", "abc", "1" * 30, "-1", "1 2"):
        with browser.http.stream(
            "GET",
            f"/api/conversations/{public_id}/events",
            headers={"Last-Event-ID": value.encode("latin-1")},
        ) as response:
            assert response.status_code == 200, value
            "".join(response.iter_text())


def test_the_network_count_waits_for_another_request_of_the_same_network(rc, world, frozen_clock):
    """Counting without the network lock lets two parallel requests both pass the ceiling: the
    second request must wait while another transaction holds that network's lock."""

    network = "a" * 64
    with rc.session_factory() as holder, rc.session_factory() as waiter:
        lock_source_quota(holder, f"network:{network}")
        waiter.execute(text("SET LOCAL lock_timeout = '300ms'"))
        with pytest.raises(OperationalError, match="lock timeout"):
            conversation_service.open_anonymous_conversation(
                waiter,
                clock=frozen_clock,
                rng=SeededRng("network-lock"),
                source_key="b" * 64,
                network=network,
            )
        waiter.rollback()
        holder.rollback()
