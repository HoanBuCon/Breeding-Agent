"""The lifecycle operations of the Keycloak adapter against a fake server (FR-IDP-06, 07)."""

import pytest
from fake_keycloak import MANAGED, FakeKeycloak, keycloak_settings

from helpdesk.core.directory import DirectoryRejectedError, NewDirectoryAccount
from helpdesk.integrations.keycloak import KeycloakDirectory

NEW = NewDirectoryAccount("binhtv", "NV0900", "Trần Văn Bình", "binhtv@endfield.local")


@pytest.fixture
def server() -> FakeKeycloak:
    fake = FakeKeycloak()
    fake.add("annv", groups=("GRP-A", MANAGED))
    fake.add("sep", privileged=True)
    return fake


@pytest.fixture
def directory(server: FakeKeycloak) -> KeycloakDirectory:
    return KeycloakDirectory(keycloak_settings(), transport=server.transport)


def test_a_new_account_is_disabled_managed_and_carries_the_code(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    directory.create_account(NEW)

    person = server.people["id-binhtv"]
    assert person.enabled is False
    assert person.groups == {MANAGED}
    assert person.attributes == {"employeeCode": ["NV0900"]}
    signed_in = [r.content for r in server.requests if r.url.path.endswith("/token")]
    assert all(b"client_id=svc-lifecycle" in body for body in signed_in)


def test_creating_again_changes_nothing(directory: KeycloakDirectory, server: FakeKeycloak) -> None:
    directory.create_account(NEW)
    written = len(server.writes)

    directory.create_account(NEW)

    assert len(server.writes) == written


@pytest.mark.parametrize(
    "taken",
    [
        NewDirectoryAccount("annv", "NV0900", "A B", "a@endfield.local"),
        NewDirectoryAccount("other", "NV0001", "A B", "o@endfield.local"),
    ],
    ids=["username", "employee-code"],
)
def test_a_name_or_code_of_somebody_else_is_refused(
    directory: KeycloakDirectory, server: FakeKeycloak, taken: NewDirectoryAccount
) -> None:
    server.people["id-annv"].attributes = {"employeeCode": ["NV0001"]}

    with pytest.raises(DirectoryRejectedError):
        directory.create_account(taken)

    assert server.writes == []


def test_a_code_that_only_starts_the_same_is_not_taken(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    server.people["id-annv"].attributes = {"employeeCode": ["NV09001"]}

    directory.create_account(NEW)

    assert "id-binhtv" in server.people


def test_disabling_also_ends_the_sessions(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    directory.disable_account("annv")

    assert server.people["id-annv"].enabled is False
    assert server.writes == [("PUT", "/users/id-annv"), ("POST", "/users/id-annv/logout")]


def test_enabling_and_requiring_a_password_change_keep_what_was_there(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    person = server.people["id-annv"]
    person.enabled, person.actions = False, ["CONFIGURE_TOTP"]

    directory.require_password_change("annv")
    directory.enable_account("annv")

    assert person.enabled is True
    assert person.actions == ["CONFIGURE_TOTP", "UPDATE_PASSWORD"]


def test_leaving_every_group_keeps_the_account_managed(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    directory.join_groups("annv", ["GRP-B"])

    directory.leave_all_groups("annv", ["GRP-A"])

    assert server.people["id-annv"].groups == {MANAGED}


def test_accounts_are_listed_with_whether_they_can_sign_in(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    for number in range(150):
        server.add(f"u{number:03d}").enabled = number % 2 == 0

    listed = directory.list_accounts()

    assert len(listed) == 151  # the privileged one is not shown
    assert (listed["u000"], listed["u149"]) == (True, False)


def test_a_demo_password_is_not_temporary(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    directory.set_password("annv", "Mau-demo-123456")

    assert server.people["id-annv"].actions == []


def test_a_privileged_account_cannot_be_touched(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    with pytest.raises(DirectoryRejectedError):
        directory.disable_account("sep")

    assert server.writes == []


def test_the_reader_sees_a_privileged_account_and_who_is_one(
    directory: KeycloakDirectory, server: FakeKeycloak
) -> None:
    server.people["id-sep"].groups = {"privileged", "GRP-B"}

    assert directory.privileged_usernames() == {"sep"}
    assert directory.inspect_account("sep").groups == {"GRP-B"}
    assert server.writes == []
