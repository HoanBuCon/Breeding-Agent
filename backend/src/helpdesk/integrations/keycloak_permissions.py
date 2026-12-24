"""What the service accounts can and cannot do, tried against the running Keycloak
(INTEGRATION_SRS 4.3 and 4.4). Run after installing and after every Keycloak upgrade.

Every command is one whose success would change nothing that matters: a membership that already
holds, a removal of one that does not exist, a password too short to be accepted, an empty
request. Commands that need a target only aim at the test users the administrator names.
"""

from collections.abc import Callable, Collection
from dataclasses import dataclass
from typing import Any

from helpdesk.core.directory import DirectoryError
from helpdesk.core.integrations import CheckOutcome, CheckResult
from helpdesk.integrations.keycloak import administration_client_id, group_id, groups_of, user_id
from helpdesk.integrations.keycloak_client import Call, KeycloakClient, Reply

# Below the minimum the installation asks for, so that no password is ever changed
_REFUSED_PASSWORD = "x"  # noqa: S105
_DONE = 204
_FORBIDDEN = 403
_BAD_REQUEST = 400


@dataclass(frozen=True)
class PermissionTargets:
    """``managed_username``: a test user in ``agent67-managed``. ``privileged_id``: the Keycloak
    id of a test user in ``privileged`` (the service account cannot look it up);
    ``privileged_group``: a business group that user already belongs to. The two group ids, when
    given, are those of ``agent67-managed`` and ``privileged``."""

    managed_username: str
    privileged_id: str
    privileged_group: str
    managed_group_id: str | None = None
    privileged_group_id: str | None = None


class _Probe:
    def __init__(self, client: KeycloakClient) -> None:
        self.client = client
        self.results: list[CheckResult] = []

    def expect(
        self, item: str, status: int, act: Callable[[Call], Reply], *, why: str = ""
    ) -> None:
        """One command and the status it must get."""

        def check(call: Call) -> str | None:
            found = act(call).status
            if found == status:
                return None
            return f"HTTP {found}, phải là {status}{why}"

        self.run(item, check)

    def run(self, item: str, check: Callable[[Call], str | None]) -> None:
        """``check`` returns what is wrong, or None."""
        try:
            problem = check(self.client.call())
        except DirectoryError as error:
            problem = error.message
        outcome = CheckOutcome.OK if problem is None else CheckOutcome.FAILED
        self.results.append(CheckResult(item, outcome, problem))

    def fail(self, item: str, problem: str) -> None:
        self.results.append(CheckResult(item, CheckOutcome.FAILED, problem))

    def skip(self, item: str, detail: str) -> None:
        self.results.append(CheckResult(item, CheckOutcome.UNVERIFIED, detail))


def _allowed(probe: _Probe, targets: PermissionTargets, group_codes: Collection[str]) -> None:
    try:
        call = probe.client.call()
        account = user_id(call, targets.managed_username)
        held = groups_of(call, account)
    except DirectoryError as error:
        probe.fail("được: tìm và đọc người dùng thử", error.message)
        return
    user = f"/users/{account}"
    lock = f"/attack-detection/brute-force/users/{account}"
    probe.expect("được: đọc người dùng thử", 200, lambda c: c.request("GET", user))
    probe.expect("được: đọc bộ đếm khóa", 200, lambda c: c.request("GET", lock))
    probe.expect("được: xóa bộ đếm khóa", _DONE, lambda c: c.request("DELETE", lock))
    probe.expect("được: ngắt phiên", _DONE, lambda c: c.request("POST", f"{user}/logout"))
    probe.expect(
        "được: đặt mật khẩu (thử mật khẩu quá ngắn)",
        _BAD_REQUEST,
        lambda c: _set_password(c, account),
    )
    for code in sorted(group_codes):
        method = "PUT" if code in held else "DELETE"

        def membership(call: Call, code: str = code, method: str = method) -> str | None:
            found = call.request(method, f"{user}/groups/{group_id(call, code)}").status
            return None if found == _DONE else f"HTTP {found}, phải là {_DONE}"

        probe.run(f"được: thấy và đổi thành viên nhóm {code}", membership)


def _set_password(call: Call, account: str) -> Reply:
    credential = {"type": "password", "value": _REFUSED_PASSWORD, "temporary": True}
    return call.request("PUT", f"/users/{account}/reset-password", body=credential)


def _refused_on_privileged(probe: _Probe, targets: PermissionTargets) -> None:
    account = targets.privileged_id
    user = f"/users/{account}"
    lock = f"/attack-detection/brute-force/users/{account}"
    why = " (404: không có người dùng mang id này)"
    refused: tuple[tuple[str, Callable[[Call], Reply]], ...] = (
        ("đọc", lambda c: c.request("GET", user)),
        ("đọc nhóm", lambda c: c.request("GET", f"{user}/groups", params={"max": 1})),
        ("đọc bộ đếm khóa", lambda c: c.request("GET", lock)),
        ("xóa bộ đếm khóa", lambda c: c.request("DELETE", lock)),
        ("đặt mật khẩu", lambda c: _set_password(c, account)),
        ("ngắt phiên", lambda c: c.request("POST", f"{user}/logout")),
        (
            "đổi nhóm",
            lambda c: c.request("PUT", f"{user}/groups/{group_id(c, targets.privileged_group)}"),
        ),
    )
    for name, act in refused:
        probe.expect(f"chặn trên người đặc quyền: {name}", _FORBIDDEN, act, why=why)


def _refused_administration(probe: _Probe, targets: PermissionTargets) -> None:
    empty_body: tuple[tuple[str, str, str, Any], ...] = (
        ("tạo người dùng", "POST", "/users", {}),
        ("tạo nhóm", "POST", "/groups", {}),
        ("sửa cấu hình realm", "PUT", "", {}),
        ("liệt kê client", "GET", "/clients", None),
    )
    for name, method, path, body in empty_body:
        probe.expect(
            f"chặn: {name}",
            _FORBIDDEN,
            lambda c, method=method, path=path, body=body: c.request(method, path, body=body),
        )

    def assign_roles(call: Call) -> Reply:
        account = user_id(call, targets.managed_username)
        return call.request("POST", f"/users/{account}/role-mappings/realm", body=[])

    probe.expect("chặn: gán vai trò cho người dùng", _FORBIDDEN, assign_roles)


def _refused_protected_groups(probe: _Probe, targets: PermissionTargets) -> None:
    """Both commands ask for a membership that already holds."""

    def keep_managed(call: Call) -> Reply:
        account = user_id(call, targets.managed_username)
        return call.request("PUT", f"/users/{account}/groups/{targets.managed_group_id}")

    def keep_privileged(call: Call) -> Reply:
        return call.request(
            "PUT", f"/users/{targets.privileged_id}/groups/{targets.privileged_group_id}"
        )

    pairs = (
        ("chặn: đổi thành viên agent67-managed", targets.managed_group_id, keep_managed),
        ("chặn: đổi thành viên privileged", targets.privileged_group_id, keep_privileged),
    )
    for item, given, act in pairs:
        if given:
            probe.expect(item, _FORBIDDEN, act)
        else:
            probe.skip(item, "chưa cho id nhóm")


def _lifecycle_refused_privileged(probe: _Probe, targets: PermissionTargets) -> None:
    user = f"/users/{targets.privileged_id}"
    probe.expect("vòng đời: chặn đọc người đặc quyền", _FORBIDDEN, lambda c: c.request("GET", user))


def _administrative_roles_are_visible(call: Call) -> str | None:
    administration_client_id(call)
    return None


def _readonly_sees_and_writes_nothing(probe: _Probe, targets: PermissionTargets) -> None:
    account = targets.privileged_id
    user = f"/users/{account}"
    lock = f"/attack-detection/brute-force/users/{account}"
    for name, path in (("hồ sơ", user), ("nhóm", f"{user}/groups"), ("bộ đếm khóa", lock)):
        probe.expect(
            f"chỉ đọc: thấy {name} người đặc quyền",
            200,
            lambda c, path=path: c.request("GET", path),
        )
    probe.run("chỉ đọc: thấy vai trò quản trị", _administrative_roles_are_visible)
    refused: tuple[tuple[str, Callable[[Call], Reply]], ...] = (
        (
            "đọc khóa của client",
            lambda c: c.request("GET", f"/clients/{administration_client_id(c)}/client-secret"),
        ),
        ("tạo người dùng", lambda c: c.request("POST", "/users", body={})),
        ("sửa người dùng", lambda c: c.request("PUT", user, body={})),
        ("đặt mật khẩu", lambda c: _set_password(c, account)),
        ("ngắt phiên", lambda c: c.request("POST", f"{user}/logout")),
        ("xóa bộ đếm khóa", lambda c: c.request("DELETE", lock)),
        (
            "đổi nhóm",
            lambda c: c.request("PUT", f"{user}/groups/{group_id(c, targets.privileged_group)}"),
        ),
        ("sửa cấu hình realm", lambda c: c.request("PUT", "", body={})),
    )
    for name, act in refused:
        probe.expect(f"chỉ đọc: chặn {name}", _FORBIDDEN, act)


def verify_permissions(
    client: KeycloakClient,
    targets: PermissionTargets,
    group_codes: Collection[str],
    *,
    lifecycle: KeycloakClient,
    readonly: KeycloakClient,
) -> list[CheckResult]:
    """``client`` is the recovery account; ``group_codes`` are the business groups it must be
    able to manage."""
    probe = _Probe(client)
    _allowed(probe, targets, group_codes)
    _refused_on_privileged(probe, targets)
    _refused_administration(probe, targets)
    _refused_protected_groups(probe, targets)
    for other, check in (
        (lifecycle, _lifecycle_refused_privileged),
        (readonly, _readonly_sees_and_writes_nothing),
    ):
        more = _Probe(other)
        check(more, targets)
        probe.results += more.results
    return probe.results
