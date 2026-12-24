"""The Keycloak adapter against a fake server."""

import json
import logging
import traceback
from collections.abc import Callable, Iterator
from typing import Any

import httpx
import pytest
from fake_keycloak import ADMIN, MANAGED, SECRET, TOKEN_PATH, FakeKeycloak, keycloak_settings

from helpdesk.core.directory import (
    CALL_TIMEOUT_SECONDS,
    DirectoryAccount,
    DirectoryError,
    DirectoryRejectedError,
    TemporaryDirectoryError,
    UnreachableDirectoryError,
)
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
    adapter = KeycloakDirectory(settings, transport=server.transport, client=client)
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


@pytest.mark.parametrize("names", [["GRP-B-OLD"], ["GRP-B", "GRP-B"]], ids=["longer", "two"])
def test_a_group_must_be_exactly_one(
    directory: KeycloakDirectory, server: FakeKeycloak, names: list[str]
) -> None:
    server.group_names = names

    with pytest.raises(DirectoryRejectedError, match="nhóm"):
        directory.add_to_group("annv", "GRP-B")

    assert server.writes == []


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
        (httpx.ReadTimeout(HOSTILE), TemporaryDirectoryError),
        (httpx.Response(500, text=HOSTILE), TemporaryDirectoryError),
        (httpx.Response(503, text=HOSTILE), UnreachableDirectoryError),
        (httpx.Response(403, text=HOSTILE), DirectoryRejectedError),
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
        httpx.Response(200, json=[{"username": "annv", "id": "../../clients"}]),
    ],
    ids=["html", "path in id"],
)
def test_a_hostile_answer_is_not_followed(
    directory: KeycloakDirectory, server: FakeKeycloak, answer: httpx.Response
) -> None:
    server.override = answer_on(f"{ADMIN}/users", answer)

    with pytest.raises(TemporaryDirectoryError):
        directory.end_sessions("annv")

    assert server.writes == []


def test_a_state_that_is_not_clear_is_not_assumed(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    unclear = httpx.Response(200, json={"enabled": "true"})
    server.override = answer_on(f"{ADMIN}/users/id-annv", unclear)

    with pytest.raises(TemporaryDirectoryError):
        directory.read_account("annv")


def test_a_sign_in_that_fails_says_what_to_check(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    answer = {"error": "invalid_client", "error_description": HOSTILE}
    server.override = answer_on(TOKEN_PATH, httpx.Response(401, json=answer))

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
    assert [result.outcome for result in directory.diagnose()] == [
        "ok",
        "ok",
        "ok",
        "ok",
        "unverified",
    ]
    assert server.writes == []

    server.hidden_groups = set(server.group_names)
    assert [result.outcome for result in directory.diagnose()][:2] == ["ok", "failed"]

    server.override = answer_on(TOKEN_PATH, httpx.Response(401))
    directory = KeycloakDirectory(keycloak_settings(), transport=server.transport)
    assert [result.outcome for result in directory.diagnose()][:2] == ["failed", "failed"]


def test_two_accounts_of_one_name_are_not_told_apart(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    del server.people["id-annv2"]
    server.add("Annv").id = "id-annv3"
    server.people["id-annv3"] = server.people.pop("id-Annv")

    with pytest.raises(DirectoryRejectedError):
        directory.end_sessions("annv")

    assert server.writes == []


def test_a_sign_in_the_server_cannot_handle_is_not_blamed_on_the_settings(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    server.override = answer_on(TOKEN_PATH, httpx.Response(500))

    with pytest.raises(TemporaryDirectoryError, match="HTTP 500"):
        directory.read_account("annv")


def test_administrators_must_be_privileged_and_roles_must_be_visible(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    server.add("quan.tri", groups=("privileged",)).administers = True
    server.people["id-annv"].administers = True

    assert directory.administrators_outside_privileged() == {"annv"}

    server.reader_sees_clients = False
    with pytest.raises(DirectoryRejectedError):
        directory.administrators_outside_privileged()
