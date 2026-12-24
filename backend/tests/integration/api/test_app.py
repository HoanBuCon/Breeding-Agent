from api_support import ORIGIN, build_harness
from fastapi.testclient import TestClient

from helpdesk.api.app import app as production_app
from helpdesk.api.app import create_app


def test_the_openapi_document_builds_with_typed_ids_for_the_client(api):
    document = api.app.openapi()

    operation_ids = [
        op["operationId"] for path in document["paths"].values() for op in path.values()
    ]
    assert len(operation_ids) == len(set(operation_ids))
    assert "conversations_send" in operation_ids
    assert "desk_triage" in operation_ids
    assert all(" " not in name for name in operation_ids)


def test_the_module_level_app_builds_without_a_database():
    assert production_app.openapi()["info"]["title"] == "IT Helpdesk API"


def test_a_request_before_startup_is_not_ready():
    unready = TestClient(create_app(), raise_server_exceptions=False)

    assert unready.get("/api/health").status_code == 503


def test_health_tells_the_client_whether_demo_mode_is_on(rc):
    assert build_harness(rc).browser().get("/health").json() == {
        "status": "ok",
        "demo_mode": True,
        "external_sign_in": False,
    }
    off = build_harness(rc, demo_mode=False).browser().get("/health").json()
    assert off == {"status": "ok", "demo_mode": False, "external_sign_in": False}


def test_an_unexpected_error_is_a_plain_500_without_details(api):
    def explode() -> None:
        raise RuntimeError("password=hunter2 in /var/secret")

    api.app.add_api_route("/api/boom", explode)

    response = api.browser().get("/boom")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "hunter2" not in response.text
    assert "RuntimeError" not in response.text


def test_cors_allows_only_the_configured_origin(api):
    browser = api.browser()
    preflight = {
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "x-requested-with",
    }

    allowed = browser.http.options("/api/auth/login", headers={"Origin": ORIGIN, **preflight})
    foreign = browser.http.options(
        "/api/auth/login", headers={"Origin": "https://evil.example", **preflight}
    )

    assert allowed.headers["access-control-allow-origin"] == ORIGIN
    assert allowed.headers["access-control-allow-credentials"] == "true"
    assert "access-control-allow-origin" not in foreign.headers
