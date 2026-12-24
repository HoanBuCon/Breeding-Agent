"""The built web app served by the API process: client routes, API answers, traversal, headers."""

import base64
import hashlib
from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from helpdesk.api.app import create_app

THEME_SCRIPT = "\n  document.title = 'x';\n"
INDEX = f'<!doctype html><script>{THEME_SCRIPT}</script><div id="root"></div>'
SECRET = "do-not-serve-me"


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    built = tmp_path / "dist"
    (built / "assets").mkdir(parents=True)
    # CRLF as a Windows checkout may write it; the browser hashes the script with LF.
    (built / "index.html").write_bytes(INDEX.replace("\n", "\r\n").encode())
    (built / "assets" / "index-abc.js").write_text("export {};", encoding="utf-8")
    (tmp_path / "secret.txt").write_text(SECRET, encoding="utf-8")
    return built


@pytest.fixture
def client(dist: Path) -> TestClient:
    return TestClient(create_app(web_dist=dist))


def test_a_missing_asset_is_not_answered_with_the_index_page(client: TestClient) -> None:
    assert client.get("/assets/index-old.js").status_code == 404


def test_pages_carry_a_policy_that_allows_only_this_origin(client: TestClient) -> None:
    headers = client.get("/chat").headers
    policy = headers["content-security-policy"]
    digest = base64.b64encode(hashlib.sha256(THEME_SCRIPT.encode()).digest()).decode()
    assert f"script-src 'self' 'sha256-{digest}';" in policy
    assert "img-src 'self' data:;" in policy
    assert "default-src 'self';" in policy
    assert "object-src 'none'" in policy
    assert "frame-ancestors 'none'" in policy
    assert "http" not in policy
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "no-referrer"


def test_client_routes_get_the_index_page(client: TestClient) -> None:
    for path in ("/", "/chat", "/desk/INC-000123", "/phone/a.b-c"):
        response = client.get(path)
        assert response.status_code == 200
        assert '<div id="root">' in response.text
        assert response.headers["cache-control"] == "no-cache"


def test_unknown_api_paths_stay_json_404(client: TestClient) -> None:
    for path in ("/api", "/api/nope", "/api/tickets/x/y/z"):
        response = client.get(path)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "Not Found"


def test_nothing_outside_the_build_is_served(client: TestClient, dist: Path) -> None:
    absolute = quote((dist.parent / "secret.txt").as_posix(), safe="")
    for path in (
        "/..%2fsecret.txt",
        "/%2e%2e%2fsecret.txt",
        "/%2e%2e%5csecret.txt",
        "/assets/..%2f..%2fsecret.txt",
        "/" + absolute,
    ):
        assert SECRET not in client.get(path).text, path
