"""The Keycloak adapter against a fake server."""

import json
import logging
import traceback
from collections.abc import Callable, Iterator
from typing import Any

import httpx
import pytest
from fake_keycloak import ADMIN, MANAGED, SECRET, TOKEN_PATH, FakeKeycloak, keycloak_settings

from helpdesk.core.config import IdentityProvider
from helpdesk.core.directory import (
    CALL_TIMEOUT_SECONDS,
    DirectoryAccount,
    DirectoryError,
    DirectoryRejectedError,
    TemporaryDirectoryError,
    UnreachableDirectoryError,
)
from helpdesk.integrations import build_directory
from helpdesk.integrations.keycloak import KeycloakDirectory
from helpdesk.integrations.keycloak_client import KeycloakClient

PASSWORD = "Canary-temp-password"
HOSTILE = "canary-hostile-body"


class Ticking:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def server() -> FakeKeycloak:
    fake = FakeKeycloak()
    fake.add("annv", groups=("GRP-A", MANAGED))
    fake.add("annv2", groups=("GRP-B",))
    return fake


@pytest.fixture
def clock() -> Ticking:
    return Ticking()


@pytest.fixture
def directory(server: FakeKeycloak, clock: Ticking) -> Iterator[KeycloakDirectory]:
    settings = keycloak_settings()
    client = KeycloakClient(settings, transport=server.transport, monotonic=clock)
    adapter = KeycloakDirectory(settings, client=client)
    yield adapter
    adapter.close()


def answer_on(path: str, response: httpx.Response | Exception) -> Callable[..., Any]:
    def override(request: httpx.Request) -> httpx.Response | None:
        if request.url.path != path:
            return None
        if isinstance(response, Exception):
            raise response
        return response

    return override


def test_an_account_is_read(directory: KeycloakDirectory, server: FakeKeycloak) -> None:
    assert directory.read_account("annv") == DirectoryAccount(
        enabled=True, locked_out=False, must_change_password=False, groups=frozenset({"GRP-A"})
    )

    person = server.people["id-annv"]
    person.enabled, person.locked, person.actions = False, True, ["UPDATE_PASSWORD"]

    found = directory.read_account("ANNV")

    assert (found.enabled, found.locked_out, found.must_change_password) == (False, True, True)
    assert server.writes == []
    assert all(
        "max" in request.url.params
        for request in server.requests
        if request.url.path.endswith(("/users", "/groups"))
    )


def test_only_the_exact_username_is_acted_on(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    """The list matches part of a name."""
    server.add("lan")
    server.add("lanh")

    directory.end_sessions("lan")

    assert server.writes == [("POST", "/users/id-lan/logout")]
    with pytest.raises(DirectoryRejectedError, match="không cho thấy"):
        directory.end_sessions("la")
    assert len(server.writes) == 1


def test_every_page_of_groups_is_read(directory: KeycloakDirectory, server: FakeKeycloak) -> None:
    codes = {f"GRP-{number:03d}" for number in range(130)}
    server.people["id-annv"].groups = set(codes)

    assert directory.read_account("annv").groups == codes


def test_subgroups_do_not_count_as_the_group(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    nested = [{"id": "gid-x", "name": "GRP-A", "path": "/other/GRP-A"}]
    server.override = answer_on(f"{ADMIN}/users/id-annv/groups", httpx.Response(200, json=nested))

    assert directory.read_account("annv").groups == frozenset()


def test_commands_are_sent_and_may_be_repeated(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    person = server.people["id-annv"]
    person.locked = True

    for _ in range(2):
        directory.clear_failed_logins("annv")
        directory.add_to_group("annv", "GRP-B")
        directory.remove_from_group("annv", "GRP-A")
        directory.set_temporary_password("annv", PASSWORD)
        directory.end_sessions("annv")

    assert (person.locked, person.groups) == (False, {"GRP-B", MANAGED})
    assert person.enabled is True
    sent = next(r for r in server.requests if r.url.path.endswith("reset-password"))
    assert json.loads(sent.content) == {"type": "password", "value": PASSWORD, "temporary": True}
    assert not any(
        request.method == "DELETE" and request.url.path.count("/") == 5
        for request in server.requests
    )


@pytest.mark.parametrize("names", [[], ["GRP-B", "GRP-B"]], ids=["none", "two"])
def test_a_group_must_be_exactly_one(
    directory: KeycloakDirectory, server: FakeKeycloak, names: list[str]
) -> None:
    server.group_names = names

    with pytest.raises(DirectoryRejectedError, match="nhóm"):
        directory.add_to_group("annv", "GRP-B")

    assert server.writes == []


def test_the_token_is_kept_and_renewed_when_it_runs_out(
    directory: KeycloakDirectory, server: FakeKeycloak, clock: Ticking
) -> None:
    directory.end_sessions("annv")
    directory.end_sessions("annv")
    assert server.tokens == 1

    clock.now += 295
    directory.end_sessions("annv")

    assert server.tokens == 2
    form = server.requests[0].content.decode()
    assert "grant_type=client_credentials" in form and "client_id=svc-recovery" in form


def test_a_refused_token_is_replaced_once(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    refused = {"Bearer token-1"}

    def override(request: httpx.Request) -> httpx.Response | None:
        if request.headers.get("Authorization") in refused:
            return httpx.Response(401)
        return None

    server.override = override
    directory.end_sessions("annv")
    assert server.tokens == 2

    refused.update({"Bearer token-2", "Bearer token-3"})
    with pytest.raises(UnreachableDirectoryError, match="không đăng nhập được"):
        directory.end_sessions("annv")
    assert server.tokens == 3


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (httpx.ConnectError(HOSTILE), UnreachableDirectoryError),
        (httpx.ConnectTimeout(HOSTILE), UnreachableDirectoryError),
        (httpx.ReadTimeout(HOSTILE), TemporaryDirectoryError),
        (httpx.RemoteProtocolError(HOSTILE), UnreachableDirectoryError),
        (httpx.Response(500, text=HOSTILE), TemporaryDirectoryError),
        (httpx.Response(408, text=HOSTILE), TemporaryDirectoryError),
        (httpx.Response(429, text=HOSTILE), UnreachableDirectoryError),
        (httpx.Response(503, text=HOSTILE), UnreachableDirectoryError),
        (httpx.Response(302, headers={"Location": "http://x/"}), UnreachableDirectoryError),
        (httpx.Response(400, json={"errorMessage": HOSTILE}), DirectoryRejectedError),
        (httpx.Response(403, text=HOSTILE), DirectoryRejectedError),
        (httpx.Response(404, text=HOSTILE), DirectoryRejectedError),
    ],
    ids=lambda value: getattr(value, "status_code", type(value).__name__),
)
def test_what_a_failure_means(
    directory: KeycloakDirectory,
    server: FakeKeycloak,
    answer: httpx.Response | Exception,
    expected: type[DirectoryError],
) -> None:
    server.override = answer_on(f"{ADMIN}/users/id-annv/reset-password", answer)

    with pytest.raises(DirectoryError) as caught:
        directory.set_temporary_password("annv", PASSWORD)

    assert type(caught.value) is expected
    shown = "".join(traceback.format_exception(caught.value))
    for secret in (PASSWORD, SECRET, HOSTILE, "token-1"):
        assert secret not in shown


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json={"not": "a list"}),
        httpx.Response(200, json=["not", "records"]),
        httpx.Response(200, json=[{"username": "annv", "id": "../../clients"}]),
        httpx.Response(200, content=b"[" + b" " * 2_000_000 + b"]"),
    ],
    ids=["html", "object", "strings", "path in id", "huge"],
)
def test_a_hostile_answer_is_not_followed(
    directory: KeycloakDirectory, server: FakeKeycloak, answer: httpx.Response
) -> None:
    server.override = answer_on(f"{ADMIN}/users", answer)

    with pytest.raises(TemporaryDirectoryError):
        directory.end_sessions("annv")

    assert server.writes == []


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/users/id-annv", {"enabled": "true"}),
        ("/users/id-annv", {"enabled": True, "requiredActions": "UPDATE_PASSWORD"}),
        ("/attack-detection/brute-force/users/id-annv", {}),
    ],
)
def test_a_state_that_is_not_clear_is_not_assumed(
    directory: KeycloakDirectory, server: FakeKeycloak, path: str, body: dict[str, Any]
) -> None:
    server.override = answer_on(ADMIN + path, httpx.Response(200, json=body))

    with pytest.raises(TemporaryDirectoryError):
        directory.read_account("annv")


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(401, json={"error": "invalid_client", "error_description": HOSTILE}),
        httpx.Response(400, text=HOSTILE),
        httpx.Response(200, text=HOSTILE),
    ],
    ids=["401", "400", "unreadable"],
)
def test_a_sign_in_that_fails_says_what_to_check(
    directory: KeycloakDirectory, server: FakeKeycloak, answer: httpx.Response
) -> None:
    server.override = answer_on(TOKEN_PATH, answer)

    with pytest.raises(UnreachableDirectoryError, match="KEYCLOAK_BASE_URL") as caught:
        directory.read_account("annv")

    shown = "".join(traceback.format_exception(caught.value))
    assert HOSTILE not in shown and SECRET not in shown


def test_the_requests_of_one_operation_share_one_time_limit(
    directory: KeycloakDirectory, server: FakeKeycloak, clock: Ticking
) -> None:
    def slow(request: httpx.Request) -> None:
        clock.now += 2

    server.override = slow

    with pytest.raises(TemporaryDirectoryError, match="không trả lời kịp"):
        directory.read_account("annv")

    limits = [request.extensions["timeout"]["read"] for request in server.requests]
    assert limits == [CALL_TIMEOUT_SECONDS, 3, 1]


def test_nothing_secret_is_logged(
    directory: KeycloakDirectory, server: FakeKeycloak, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)

    directory.set_temporary_password("annv", PASSWORD)

    for secret in (PASSWORD, SECRET, "token-1"):
        assert secret not in caplog.text


def test_diagnosis_reads_only(directory: KeycloakDirectory, server: FakeKeycloak) -> None:
    assert [result.outcome for result in directory.diagnose()] == ["ok", "ok", "unverified"]
    assert server.writes == []

    server.hidden_groups = set(server.group_names)
    assert [result.outcome for result in directory.diagnose()][:2] == ["ok", "failed"]

    server.override = answer_on(TOKEN_PATH, httpx.Response(401))
    directory = KeycloakDirectory(keycloak_settings(), transport=server.transport)
    assert [result.outcome for result in directory.diagnose()][:2] == ["failed", "failed"]


def test_an_adapter_is_built_only_for_an_external_system() -> None:
    local = keycloak_settings(identity_provider=IdentityProvider.SIMULATED)

    assert build_directory(local) is None
    built = build_directory(keycloak_settings())
    assert isinstance(built, KeycloakDirectory)
    built.close()


def test_two_accounts_of_one_name_are_not_told_apart(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    del server.people["id-annv2"]
    server.add("Annv").id = "id-annv3"
    server.people["id-annv3"] = server.people.pop("id-Annv")

    with pytest.raises(DirectoryRejectedError):
        directory.end_sessions("annv")

    assert server.writes == []


def test_a_group_with_a_longer_name_is_not_the_group(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    server.group_names = ["GRP-B-OLD"]

    with pytest.raises(DirectoryRejectedError):
        directory.add_to_group("annv", "GRP-B")

    assert server.writes == []


@pytest.mark.parametrize(
    ("status", "expected"),
    [(500, TemporaryDirectoryError), (429, UnreachableDirectoryError)],
)
def test_a_sign_in_the_server_cannot_handle_is_not_blamed_on_the_settings(
    directory: KeycloakDirectory,
    server: FakeKeycloak,
    status: int,
    expected: type[DirectoryError],
) -> None:
    server.override = answer_on(TOKEN_PATH, httpx.Response(status))

    with pytest.raises(expected, match=f"HTTP {status}") as caught:
        directory.read_account("annv")

    assert type(caught.value) is expected
