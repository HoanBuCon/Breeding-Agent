from api_support import ORIGIN, build_harness


def test_health_tells_the_client_whether_demo_mode_is_on(rc):
    assert build_harness(rc).browser().get("/health").json() == {
        "status": "ok",
        "demo_mode": True,
        "external_sign_in": False,
        "demo_reset": False,
    }
    off = build_harness(rc, demo_mode=False).browser().get("/health").json()
    assert off == {
        "status": "ok",
        "demo_mode": False,
        "external_sign_in": False,
        "demo_reset": False,
    }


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
