"""Directory adapter for Keycloak, admin REST API, tried with Keycloak 26.8.4 (INTEGRATION_SRS
4). It acts as the recovery service account and has no way to delete anything.

Keycloak is taken as it is: what it does differently from what one expects is handled here. The
user list filters loosely and returns 100 rows unless told otherwise, so usernames are compared
again and every list asks for a size. An account the service account may not see looks like one
that does not exist.
"""

from collections.abc import Callable
from typing import Any

import httpx

from helpdesk.core.config import Settings
from helpdesk.core.directory import (
    DirectoryAccount,
    DirectoryRejectedError,
    TemporaryDirectoryError,
)
from helpdesk.core.integrations import CheckOutcome, CheckResult
from helpdesk.integrations.keycloak_client import (
    Call,
    KeycloakClient,
    checked_identifier,
    raise_for,
)

TESTED_PRODUCT_VERSION = "26.8.x"
_PAGE_SIZE = 100
_PASSWORD_CHANGE = "UPDATE_PASSWORD"  # noqa: S105 - the name of a required action
_NOT_VISIBLE = (
    "Hệ thống tài khoản không cho thấy tài khoản này (không có, hoặc nằm ngoài phạm vi được phép)."
)
_GROUP_NOT_USABLE = "Hệ thống tài khoản không cho thấy đúng một nhóm mang mã cần dùng."
_UNEXPECTED = "Hệ thống tài khoản trả về dữ liệu không đúng dạng."


def _rows(call: Call, path: str, what: str, **params: str | int) -> list[dict[str, Any]]:
    reply = call.request("GET", path, params=params)
    raise_for(reply, what)
    data = reply.data()
    if not isinstance(data, list) or not all(isinstance(row, dict) for row in data):
        raise TemporaryDirectoryError(_UNEXPECTED)
    return data


def _record(call: Call, path: str, what: str) -> dict[str, Any]:
    reply = call.request("GET", path)
    raise_for(reply, what)
    data = reply.data()
    if not isinstance(data, dict):
        raise TemporaryDirectoryError(_UNEXPECTED)
    return data


def _flag(data: dict[str, Any], name: str) -> bool:
    value = data.get(name)
    if not isinstance(value, bool):
        raise TemporaryDirectoryError(_UNEXPECTED)
    return value


def user_id(call: Call, username: str) -> str:
    rows = _rows(call, "/users", "tìm tài khoản", username=username, exact="true", max=2, first=0)
    matches = [
        row for row in rows if str(row.get("username", "")).casefold() == username.casefold()
    ]
    if len(matches) != 1:
        raise DirectoryRejectedError(_NOT_VISIBLE)
    return checked_identifier(matches[0].get("id"))


def group_id(call: Call, code: str) -> str:
    """The id of the top-level group named ``code``."""
    rows = _rows(call, "/groups", "tìm nhóm", search=code, exact="true", max=_PAGE_SIZE, first=0)
    matches = [row for row in rows if row.get("name") == code and row.get("path") == f"/{code}"]
    if len(matches) != 1:
        raise DirectoryRejectedError(_GROUP_NOT_USABLE)
    return checked_identifier(matches[0].get("id"))


def groups_of(call: Call, account_id: str) -> frozenset[str]:
    """Names of the top-level groups of the account that the service account may see."""
    names: set[str] = set()
    first = 0
    while True:
        rows = _rows(call, f"/users/{account_id}/groups", "đọc nhóm", first=first, max=_PAGE_SIZE)
        names.update(
            str(row.get("name")) for row in rows if row.get("path") == f"/{row.get('name')}"
        )
        if len(rows) < _PAGE_SIZE:
            return frozenset(names)
        first += _PAGE_SIZE


class KeycloakDirectory:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
        client: KeycloakClient | None = None,
    ) -> None:
        self._client = client or KeycloakClient(settings, transport=transport)

    def close(self) -> None:
        self._client.close()

    def read_account(self, username: str) -> DirectoryAccount:
        call = self._client.call()
        account_id = user_id(call, username)
        user = _record(call, f"/users/{account_id}", "đọc tài khoản")
        groups = groups_of(call, account_id)
        lock = _record(
            call, f"/attack-detection/brute-force/users/{account_id}", "đọc trạng thái khóa"
        )
        actions = user.get("requiredActions", [])
        if not isinstance(actions, list):
            raise TemporaryDirectoryError(_UNEXPECTED)
        return DirectoryAccount(
            enabled=_flag(user, "enabled"),
            locked_out=_flag(lock, "disabled"),
            must_change_password=_PASSWORD_CHANGE in actions,
            groups=groups,
        )

    def clear_failed_logins(self, username: str) -> None:
        self._change(
            username,
            "mở khóa đăng nhập",
            lambda call, account_id: call.request(
                "DELETE", f"/attack-detection/brute-force/users/{account_id}"
            ),
        )

    def set_temporary_password(self, username: str, password: str) -> None:
        credential = {"type": "password", "value": password, "temporary": True}
        self._change(
            username,
            "đặt mật khẩu",
            lambda call, account_id: call.request(
                "PUT", f"/users/{account_id}/reset-password", body=credential
            ),
        )

    def end_sessions(self, username: str) -> None:
        self._change(
            username,
            "ngắt phiên",
            lambda call, account_id: call.request("POST", f"/users/{account_id}/logout"),
        )

    def add_to_group(self, username: str, group_code: str) -> None:
        self._change_membership(username, group_code, "PUT", "thêm vào nhóm")

    def remove_from_group(self, username: str, group_code: str) -> None:
        self._change_membership(username, group_code, "DELETE", "gỡ khỏi nhóm")

    def diagnose(self) -> list[CheckResult]:
        """Read-only checks that the service account can sign in and see something."""
        results = [
            self._readable("Keycloak: đọc người dùng", "/users"),
            self._readable("Keycloak: đọc nhóm", "/groups"),
        ]
        results.append(
            CheckResult(
                "Keycloak: quyền ghi của tài khoản khôi phục",
                CheckOutcome.UNVERIFIED,
                "chạy helpdesk-admin verify-keycloak-permissions",
            )
        )
        return results

    def _readable(self, item: str, path: str) -> CheckResult:
        try:
            rows = _rows(self._client.call(), path, "đọc thử", first=0, max=1)
        except (DirectoryRejectedError, TemporaryDirectoryError) as error:
            return CheckResult(item, CheckOutcome.FAILED, error.message)
        if not rows:
            return CheckResult(
                item, CheckOutcome.FAILED, "không thấy mục nào: tài khoản dịch vụ thiếu quyền"
            )
        return CheckResult(item, CheckOutcome.OK)

    def _change_membership(self, username: str, group_code: str, method: str, what: str) -> None:
        self._change(
            username,
            what,
            lambda call, account_id: call.request(
                method, f"/users/{account_id}/groups/{group_id(call, group_code)}"
            ),
        )

    def _change(self, username: str, what: str, send: Callable[[Call, str], Any]) -> None:
        call = self._client.call()
        raise_for(send(call, user_id(call, username)), what)
