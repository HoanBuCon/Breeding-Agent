"""Sign-in through the external account system over HTTP (FR-IDP-08, FR-IDP-11)."""

from dataclasses import replace
from urllib.parse import parse_qs, urlsplit

import pytest
from api_support import ORIGIN, build_harness
from external_rows import External
from fake_sign_in import FakeSignIn
from fastapi.testclient import TestClient
from sqlalchemy import select

from helpdesk.api.app import create_app
from helpdesk.api.external_sessions import ExternalSessions
from helpdesk.api.security import CSRF_HEADER, CSRF_VALUE
from helpdesk.models.audit import AuditLog


@pytest.fixture
def external(settings, app_engine, owner_session, frozen_clock, seeded_rng) -> External:
    return External(settings, app_engine, owner_session, frozen_clock, seeded_rng)


@pytest.fixture
def provider(external: External) -> FakeSignIn:
    provider = FakeSignIn()
    provider.add("sub-alice", external.alice.code)
    provider.signing_in = "sub-alice"
    return provider


@pytest.fixture
def client(external: External, provider: FakeSignIn) -> TestClient:
    rc = external.rc
    core = build_harness(rc).core
    sessions = ExternalSessions(
        provider, rc.clock, rc.rng, public_url="http://testserver", max_age_seconds=3600
    )
    app = create_app(replace(core, rc=replace(core.rc, directory=rc.directory), external=sessions))
    return TestClient(app, headers={CSRF_HEADER: CSRF_VALUE, "Origin": ORIGIN})


def sign_in(client: TestClient, return_to: str = "/tickets") -> str:
    """Through start and callback; returns where the browser ends up."""
    start = client.get(f"/api/auth/oidc/start?return_to={return_to}", follow_redirects=False)
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    end = client.get(f"/api/auth/oidc/callback?state={state}&code=c-1", follow_redirects=False)
    return end.headers["location"]


def test_sign_in_opens_a_session_and_logout_ends_it_on_both_sides(
    client: TestClient, provider: FakeSignIn, external: External
) -> None:
    assert sign_in(client) == "/tickets"
    cookie = client.cookies["hd_session"]
    assert client.get("/api/auth/me").json()["employee_code"] == external.alice.code

    assert client.post("/api/auth/logout").status_code == 204

    assert provider.ended == ["refresh-1"]
    client.cookies.set("hd_session", cookie)
    assert client.get("/api/auth/me").status_code == 401


def test_signing_in_again_replaces_the_session_without_ending_the_shared_sign_in(
    client: TestClient, provider: FakeSignIn
) -> None:
    sign_in(client)
    first = client.cookies["hd_session"]

    sign_in(client)

    assert provider.ended == []
    assert client.get("/api/auth/me").status_code == 200
    client.cookies.clear()
    client.cookies.set("hd_session", first)
    assert client.get("/api/auth/me").status_code == 401


def test_a_refused_sign_in_leaves_no_session_here_or_over_there(
    client: TestClient, provider: FakeSignIn, external: External
) -> None:
    provider.add("sub-twin", external.alice.code)

    assert sign_in(client) == "/login?login_error=not_linked"

    assert provider.ended == ["refresh-1"]
    assert client.get("/api/auth/me").status_code == 401
    reasons = [
        row.details["result"]
        for row in external.owner.scalars(select(AuditLog).where(AuditLog.action == "auth.login"))
    ]
    assert reasons == ["duplicate_employee_code"]


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/auth/login", {"username": "nv0001", "password": "x" * 12}),
        ("/api/auth/demo-login", {"employee_code": "NV0001"}),
    ],
)
def test_the_local_ways_in_are_closed(client: TestClient, path: str, body: dict) -> None:
    assert client.post(path, json=body).status_code == 404
