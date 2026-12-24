"""``verify-keycloak-permissions`` against a fake server."""

import pytest
from fake_keycloak import MANAGED, PRIVILEGED, FakeKeycloak, keycloak_settings

from helpdesk.core.integrations import CheckOutcome, CheckResult
from helpdesk.integrations.keycloak_client import KeycloakClient
from helpdesk.integrations.keycloak_permissions import PermissionTargets, verify_permissions

CODES = ("GRP-A", "GRP-B")
TARGETS = PermissionTargets("annv", "id-boss", "GRP-B", f"gid-{MANAGED}", f"gid-{PRIVILEGED}")


@pytest.fixture
def server() -> FakeKeycloak:
    fake = FakeKeycloak()
    fake.add("annv", groups=("GRP-A", MANAGED))
    fake.add("boss", privileged=True, groups=("GRP-B", PRIVILEGED))
    return fake


def run(server: FakeKeycloak, targets: PermissionTargets = TARGETS) -> list[CheckResult]:
    client, lifecycle, readonly = (
        KeycloakClient(keycloak_settings(), transport=server.transport, account=account)
        for account in ("recovery", "lifecycle", "readonly")
    )
    try:
        return verify_permissions(client, targets, CODES, lifecycle=lifecycle, readonly=readonly)
    finally:
        client.close()
        lifecycle.close()
        readonly.close()


def failed(results: list[CheckResult]) -> list[str]:
    return [result.item for result in results if result.outcome is CheckOutcome.FAILED]


def test_the_intended_permissions_pass_and_nothing_changes(server: FakeKeycloak) -> None:
    results = run(server)

    assert failed(results) == []
    assert {result.outcome for result in results} == {CheckOutcome.OK}
    person = server.people["id-annv"]
    assert (person.groups, person.actions) == ({"GRP-A", MANAGED}, [])
    assert not any(
        "boss" in path for method, path in server.writes if method == "DELETE" and "groups" in path
    )


@pytest.mark.parametrize(
    ("allowed", "expected"),
    [
        ("privileged users", 9),
        ("writes by the reader", 7),
        ("administration", 5),
    ],
)
def test_a_permission_too_many_is_found(server: FakeKeycloak, allowed: str, expected: int) -> None:
    server.lets.add(allowed)

    assert len(failed(run(server))) == expected


def test_a_group_the_account_cannot_see_is_found(server: FakeKeycloak) -> None:
    server.hidden_groups.add("GRP-A")

    assert failed(run(server)) == ["được: thấy và đổi thành viên nhóm GRP-A"]


def test_an_unknown_privileged_id_is_not_taken_for_a_refusal(server: FakeKeycloak) -> None:
    targets = PermissionTargets("annv", "id-nobody", "GRP-B")

    results = run(server, targets)

    assert "chặn trên người đặc quyền: đọc" in failed(results)
    unverified = [r for r in results if r.outcome is CheckOutcome.UNVERIFIED]
    assert len(unverified) == 2
