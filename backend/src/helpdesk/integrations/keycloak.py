"""Directory adapter for Keycloak, admin REST API, tried with Keycloak 26.8.4 (INTEGRATION_SRS
4). It acts as the recovery service account for locks, passwords and the groups of an approved
access, and as the lifecycle account for joiners, movers, leavers and the security hold
(INTEGRATION_SRS 4.3), and as the read-only account for privileged accounts. It has no way to
delete an account.

Keycloak is taken as it is: what it does differently from what one expects is handled here. The
user list filters loosely and returns 100 rows unless told otherwise, so usernames are compared
again and every list asks for a size. An account the service account may not see looks like one
that does not exist.
"""

from collections.abc import Callable, Collection
from typing import Any

import httpx

from helpdesk.core.config import Settings
from helpdesk.core.directory import (
    DirectoryAccount,
    DirectoryRejectedError,
    NewDirectoryAccount,
    TemporaryDirectoryError,
)
from helpdesk.core.integrations import CheckOutcome, CheckResult
from helpdesk.core.sign_in import ExternalIdentity
from helpdesk.integrations.keycloak_client import (
    Call,
    KeycloakClient,
    checked_identifier,
    raise_for,
)

TESTED_PRODUCT_VERSION = "26.8.x"
MANAGED_GROUP = "agent67-managed"  # what the service accounts may act on; never taken away
PRIVILEGED_GROUP = "privileged"  # whom they may not
_EMPLOYEE_CODE = "employeeCode"
_NAME_TAKEN = (
    "Tên đăng nhập, email hoặc mã nhân viên đã thuộc về một tài khoản khác ở hệ thống tài khoản."
)
_PAGE_SIZE = 100
_PASSWORD_CHANGE = "UPDATE_PASSWORD"  # noqa: S105 - the name of a required action
_ADMIN_CLIENT = "realm-management"
_NOT_VISIBLE = (
    "Hệ thống tài khoản không cho thấy tài khoản này (không có, hoặc nằm ngoài phạm vi được phép)."
)
_ROLES_NOT_VISIBLE = "Tài khoản chỉ đọc không thấy vai trò quản trị (thiếu quyền view-clients)."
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
    row = _visible_user(call, username)
    if row is None:
        raise DirectoryRejectedError(_NOT_VISIBLE)
    return checked_identifier(row.get("id"))


def group_id(call: Call, code: str) -> str:
    """The id of the top-level group named ``code``."""
    rows = _rows(call, "/groups", "tìm nhóm", search=code, exact="true", max=_PAGE_SIZE, first=0)
    matches = [row for row in rows if row.get("name") == code and row.get("path") == f"/{code}"]
    if len(matches) != 1:
        raise DirectoryRejectedError(_GROUP_NOT_USABLE)
    return checked_identifier(matches[0].get("id"))


def administration_client_id(call: Call) -> str:
    """The client that holds the administrative roles of the realm. Without the permission to see
    it Keycloak shows every account as having no such role, hence the error."""
    rows = _rows(call, "/clients", "tìm vai trò quản trị", clientId=_ADMIN_CLIENT)
    matches = [row for row in rows if row.get("clientId") == _ADMIN_CLIENT]
    if len(matches) != 1:
        raise DirectoryRejectedError(_ROLES_NOT_VISIBLE)
    return checked_identifier(matches[0].get("id"))


def _visible_user(call: Call, username: str) -> dict[str, Any] | None:
    rows = _rows(call, "/users", "tìm tài khoản", username=username, exact="true", max=2, first=0)
    matches = [
        row for row in rows if str(row.get("username", "")).casefold() == username.casefold()
    ]
    if len(matches) > 1:
        raise DirectoryRejectedError(_NOT_VISIBLE)
    return matches[0] if matches else None


def _employee_codes(row: dict[str, Any]) -> list[str]:
    values = (row.get("attributes") or {}).get(_EMPLOYEE_CODE, [])
    return [str(value) for value in values]


def _code_holders(call: Call, employee_code: str) -> list[dict[str, Any]]:
    # The filter is ignored when misspelt, so every row is compared again.
    query = f"{_EMPLOYEE_CODE}:{employee_code}"
    rows = _rows(call, "/users", "tìm mã nhân viên", q=query, max=_PAGE_SIZE, first=0)
    return [row for row in rows if employee_code in _employee_codes(row)]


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


def _account_state(call: Call, username: str) -> DirectoryAccount:
    account_id = user_id(call, username)
    user = _record(call, f"/users/{account_id}", "đọc tài khoản")
    return _state_of(call, account_id, user)


def _state_of(call: Call, account_id: str, user: dict[str, Any]) -> DirectoryAccount:
    groups = groups_of(call, account_id)
    lock = _record(call, f"/attack-detection/brute-force/users/{account_id}", "đọc trạng thái khóa")
    actions = user.get("requiredActions", [])
    if not isinstance(actions, list):
        raise TemporaryDirectoryError(_UNEXPECTED)
    return DirectoryAccount(
        enabled=_flag(user, "enabled"),
        locked_out=_flag(lock, "disabled"),
        must_change_password=_PASSWORD_CHANGE in actions,
        groups=groups - {MANAGED_GROUP, PRIVILEGED_GROUP},
    )


class KeycloakReader:
    """The read-only service account: it sees everybody, privileged accounts included. It sends
    nothing but GET (INTEGRATION_SRS 4.3)."""

    def __init__(self, client: KeycloakClient) -> None:
        self._client = client

    def close(self) -> None:
        self._client.close()

    def read_account(self, username: str) -> DirectoryAccount:
        return _account_state(self._client.call(), username)

    def privileged_usernames(self) -> frozenset[str]:
        return self._members(PRIVILEGED_GROUP)

    def identity(self, subject: str) -> ExternalIdentity:
        call = self._client.call()
        account_id = checked_identifier(subject)
        user = _record(call, f"/users/{account_id}", "đọc tài khoản")
        credentials = _rows(call, f"/users/{account_id}/credentials", "đọc thông tin mật khẩu")
        return ExternalIdentity(
            account=_state_of(call, account_id, user),
            username=str(user.get("username", "")),
            employee_codes=tuple(_employee_codes(user)),
            password_set_at=next(
                (row.get("createdDate") for row in credentials if row.get("type") == "password"),
                None,
            ),
        )

    def holders_of_code(self, employee_code: str) -> frozenset[str]:
        rows = _code_holders(self._client.call(), employee_code)
        return frozenset(str(row.get("id")) for row in rows)

    def group_members(self, group_codes: Collection[str]) -> dict[str, frozenset[str]]:
        groups: dict[str, set[str]] = {}
        for code in sorted(group_codes):
            for username in self._members(code):
                groups.setdefault(username, set()).add(code)
        return {username: frozenset(codes) for username, codes in groups.items()}

    def administrators_outside_privileged(self) -> frozenset[str]:
        """Roles count however they are held: directly, through a group or in a composite."""
        privileged = self.privileged_usernames()
        roles = f"role-mappings/clients/{administration_client_id(self._client.call())}/composite"
        found: set[str] = set()
        first = 0
        while True:
            rows = _rows(self._client.call(), "/users", "liệt kê", first=first, max=_PAGE_SIZE)
            for row in rows:
                username = str(row.get("username", "")).casefold()
                if username in privileged:
                    continue
                path = f"/users/{checked_identifier(row.get('id'))}/{roles}"
                # A call each: the requests of one call share one time limit.
                if _rows(self._client.call(), path, "đọc vai trò"):
                    found.add(username)
            if len(rows) < _PAGE_SIZE:
                return frozenset(found)
            first += _PAGE_SIZE

    def _members(self, group_code: str) -> frozenset[str]:
        call = self._client.call()
        members = f"/groups/{group_id(call, group_code)}/members"
        names: set[str] = set()
        first = 0
        while True:
            rows = _rows(call, members, "đọc thành viên nhóm", first=first, max=_PAGE_SIZE)
            names.update(str(row.get("username", "")).casefold() for row in rows)
            if len(rows) < _PAGE_SIZE:
                return frozenset(names)
            first += _PAGE_SIZE

    def check(self) -> None:
        """Raises ``DirectoryError`` when it cannot do what it is for."""
        self.privileged_usernames()
        administration_client_id(self._client.call())


class KeycloakDirectory:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
        client: KeycloakClient | None = None,
    ) -> None:
        self._client = client or KeycloakClient(settings, transport=transport)
        self._lifecycle = KeycloakClient(settings, transport=transport, account="lifecycle")
        self._reader = KeycloakReader(
            KeycloakClient(settings, transport=transport, account="readonly")
        )

    def close(self) -> None:
        self._client.close()
        self._lifecycle.close()
        self._reader.close()

    def read_account(self, username: str) -> DirectoryAccount:
        return _account_state(self._client.call(), username)

    def inspect_account(self, username: str) -> DirectoryAccount:
        return self._reader.read_account(username)

    def privileged_usernames(self) -> frozenset[str]:
        return self._reader.privileged_usernames()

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

    def create_account(self, account: NewDirectoryAccount) -> None:
        call = self._lifecycle.call()
        existing = _visible_user(call, account.username)
        if existing is not None:
            if account.employee_code not in _employee_codes(existing):
                raise DirectoryRejectedError(_NAME_TAKEN)
            return
        # Keycloak accepts the same employee code twice, which would blur who is who (FR-IDP-08).
        if _code_holders(call, account.employee_code):
            raise DirectoryRejectedError(_NAME_TAKEN)
        *family, given = account.full_name.split() or [account.username]
        body = {
            "username": account.username,
            "email": account.email,
            "firstName": given,
            "lastName": " ".join(family) or given,
            "enabled": False,
            "attributes": {_EMPLOYEE_CODE: [account.employee_code]},
            "groups": [f"/{MANAGED_GROUP}"],
        }
        raise_for(call.request("POST", "/users", body=body), "tạo tài khoản")

    def enable_account(self, username: str) -> None:
        self._change(
            username,
            "bật tài khoản",
            lambda call, account_id: call.request(
                "PUT", f"/users/{account_id}", body={"enabled": True}
            ),
            client=self._lifecycle,
        )

    def disable_account(self, username: str) -> None:
        call = self._lifecycle.call()
        account_id = user_id(call, username)
        reply = call.request("PUT", f"/users/{account_id}", body={"enabled": False})
        raise_for(reply, "vô hiệu hóa tài khoản")
        raise_for(call.request("POST", f"/users/{account_id}/logout"), "ngắt phiên")

    def require_password_change(self, username: str) -> None:
        call = self._lifecycle.call()
        account_id = user_id(call, username)
        actions = _record(call, f"/users/{account_id}", "đọc tài khoản").get("requiredActions", [])
        if not isinstance(actions, list):
            raise TemporaryDirectoryError(_UNEXPECTED)
        body = {"requiredActions": sorted({*actions, _PASSWORD_CHANGE})}
        raise_for(call.request("PUT", f"/users/{account_id}", body=body), "buộc đổi mật khẩu")

    def join_groups(self, username: str, group_codes: Collection[str]) -> None:
        call = self._lifecycle.call()
        account_id = user_id(call, username)
        for code in sorted(group_codes):
            reply = call.request("PUT", f"/users/{account_id}/groups/{group_id(call, code)}")
            raise_for(reply, "thêm vào nhóm")

    def leave_groups(self, username: str, group_codes: Collection[str]) -> None:
        call = self._lifecycle.call()
        self._leave(call, user_id(call, username), group_codes)

    def leave_all_groups(self, username: str, known: Collection[str]) -> None:
        call = self._lifecycle.call()
        account_id = user_id(call, username)
        held = groups_of(call, account_id) - {MANAGED_GROUP}
        self._leave(call, account_id, held | set(known))

    def set_password(self, username: str, password: str) -> None:
        credential = {"type": "password", "value": password, "temporary": False}
        self._change(
            username,
            "đặt mật khẩu",
            lambda call, account_id: call.request(
                "PUT", f"/users/{account_id}/reset-password", body=credential
            ),
        )

    def group_members(self, group_codes: Collection[str]) -> dict[str, frozenset[str]]:
        return self._reader.group_members(group_codes)

    def administrators_outside_privileged(self) -> frozenset[str]:
        return self._reader.administrators_outside_privileged()

    def list_accounts(self) -> dict[str, bool]:
        accounts: dict[str, bool] = {}
        first = 0
        while True:
            rows = _rows(self._lifecycle.call(), "/users", "liệt kê", first=first, max=_PAGE_SIZE)
            for row in rows:
                accounts[str(row.get("username"))] = _flag(row, "enabled")
            if len(rows) < _PAGE_SIZE:
                return accounts
            first += _PAGE_SIZE

    def diagnose(self) -> list[CheckResult]:
        """Read-only checks that the service account can sign in and see something."""
        results = [
            self._readable("Keycloak: đọc người dùng", "/users"),
            self._readable("Keycloak: đọc nhóm", "/groups"),
            self._readable(
                "Keycloak: tài khoản vòng đời đọc người dùng", "/users", self._lifecycle
            ),
        ]
        try:
            self._reader.check()
            results.append(CheckResult("Keycloak: tài khoản chỉ đọc", CheckOutcome.OK))
        except (DirectoryRejectedError, TemporaryDirectoryError) as error:
            results.append(
                CheckResult("Keycloak: tài khoản chỉ đọc", CheckOutcome.FAILED, error.message)
            )
        results.append(
            CheckResult(
                "Keycloak: quyền ghi của tài khoản khôi phục",
                CheckOutcome.UNVERIFIED,
                "chạy helpdesk-admin verify-keycloak-permissions",
            )
        )
        return results

    def _readable(self, item: str, path: str, client: KeycloakClient | None = None) -> CheckResult:
        try:
            rows = _rows((client or self._client).call(), path, "đọc thử", first=0, max=1)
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

    def _leave(self, call: Call, account_id: str, group_codes: Collection[str]) -> None:
        for code in sorted(group_codes):
            reply = call.request("DELETE", f"/users/{account_id}/groups/{group_id(call, code)}")
            raise_for(reply, "gỡ khỏi nhóm")

    def _change(
        self,
        username: str,
        what: str,
        send: Callable[[Call, str], Any],
        *,
        client: KeycloakClient | None = None,
    ) -> None:
        call = (client or self._client).call()
        raise_for(send(call, user_id(call, username)), what)
