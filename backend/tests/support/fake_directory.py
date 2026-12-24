"""An external account system in memory: a lock after wrong passwords and a disabled flag that
are separate, groups, and a password that only this system knows.

``hook(operation, username, phase)`` is called before and after every call, so that a test can
make the process die or the system fail at that point. ``failures`` makes one operation raise.
"""

from collections.abc import Callable, Collection
from dataclasses import dataclass, field

from helpdesk.core.directory import (
    DirectoryAccount,
    DirectoryError,
    DirectoryRejectedError,
    NewDirectoryAccount,
)

Hook = Callable[[str, str, str], None]

WRITES = (
    "clear_failed_logins",
    "set_temporary_password",
    "end_sessions",
    "add_to_group",
    "remove_from_group",
    "create_account",
    "enable_account",
    "disable_account",
    "require_password_change",
    "join_groups",
    "leave_groups",
    "leave_all_groups",
    "set_password",
)


@dataclass
class Stored:
    enabled: bool = True
    locked_out: bool = False
    must_change_password: bool = False
    groups: set[str] = field(default_factory=set)
    password: str = "original-password"
    sessions: int = 1
    employee_code: str = ""
    privileged: bool = False  # only the read-only account may see it


class FakeDirectory:
    def __init__(self) -> None:
        self.accounts: dict[str, Stored] = {}
        self.administrators: frozenset[str] = frozenset()
        self.calls: list[str] = []
        self.hook: Hook = lambda _operation, _username, _phase: None
        self.failures: dict[str, DirectoryError] = {}

    @property
    def writes(self) -> list[str]:
        return [name for name in self.calls if name in WRITES]

    def _call[T](self, operation: str, username: str, act: Callable[[Stored], T]) -> T:
        self.hook(operation, username, "before")
        self.calls.append(operation)
        if operation in self.failures:
            raise self.failures[operation]
        stored = self.accounts.get(username)
        if stored is None or stored.privileged:
            raise DirectoryRejectedError("no such account")
        result = act(stored)
        self.hook(operation, username, "after")
        return result

    def read_account(self, username: str) -> DirectoryAccount:
        return self._call(
            "read_account",
            username,
            lambda stored: DirectoryAccount(
                enabled=stored.enabled,
                locked_out=stored.locked_out,
                must_change_password=stored.must_change_password,
                groups=frozenset(stored.groups),
            ),
        )

    def clear_failed_logins(self, username: str) -> None:
        def act(stored: Stored) -> None:
            stored.locked_out = False

        self._call("clear_failed_logins", username, act)

    def set_temporary_password(self, username: str, password: str) -> None:
        def act(stored: Stored) -> None:
            stored.password = password
            stored.must_change_password = True

        self._call("set_temporary_password", username, act)

    def end_sessions(self, username: str) -> None:
        def act(stored: Stored) -> None:
            stored.sessions = 0

        self._call("end_sessions", username, act)

    def add_to_group(self, username: str, group_code: str) -> None:
        self._call("add_to_group", username, lambda stored: stored.groups.add(group_code))

    def remove_from_group(self, username: str, group_code: str) -> None:
        self._call("remove_from_group", username, lambda stored: stored.groups.discard(group_code))

    def create_account(self, account: NewDirectoryAccount) -> None:
        self.hook("create_account", account.username, "before")
        self.calls.append("create_account")
        if "create_account" in self.failures:
            raise self.failures["create_account"]
        stored = self.accounts.get(account.username)
        others = [s for name, s in self.accounts.items() if name != account.username]
        if (stored and stored.employee_code != account.employee_code) or any(
            s.employee_code == account.employee_code for s in others
        ):
            raise DirectoryRejectedError("taken")
        if stored is None:
            self.accounts[account.username] = Stored(
                enabled=False, password="", sessions=0, employee_code=account.employee_code
            )
        self.hook("create_account", account.username, "after")

    def enable_account(self, username: str) -> None:
        def act(stored: Stored) -> None:
            stored.enabled = True

        self._call("enable_account", username, act)

    def disable_account(self, username: str) -> None:
        def act(stored: Stored) -> None:
            stored.enabled = False
            stored.sessions = 0

        self._call("disable_account", username, act)

    def require_password_change(self, username: str) -> None:
        def act(stored: Stored) -> None:
            stored.must_change_password = True

        self._call("require_password_change", username, act)

    def join_groups(self, username: str, group_codes: Collection[str]) -> None:
        self._call("join_groups", username, lambda stored: stored.groups.update(group_codes))

    def leave_groups(self, username: str, group_codes: Collection[str]) -> None:
        def act(stored: Stored) -> None:
            stored.groups.difference_update(group_codes)

        self._call("leave_groups", username, act)

    def leave_all_groups(self, username: str, known: Collection[str]) -> None:
        self._call("leave_all_groups", username, lambda stored: stored.groups.clear())

    def set_password(self, username: str, password: str) -> None:
        def act(stored: Stored) -> None:
            stored.password = password
            stored.must_change_password = False

        self._call("set_password", username, act)

    def inspect_account(self, username: str) -> DirectoryAccount:
        self.calls.append("inspect_account")
        if "inspect_account" in self.failures:
            raise self.failures["inspect_account"]
        stored = self.accounts.get(username)
        if stored is None:
            raise DirectoryRejectedError("not visible")
        return DirectoryAccount(
            enabled=stored.enabled,
            locked_out=stored.locked_out,
            must_change_password=stored.must_change_password,
            groups=frozenset(stored.groups),
        )

    def privileged_usernames(self) -> frozenset[str]:
        self.calls.append("privileged_usernames")
        return frozenset(n.casefold() for n, s in self.accounts.items() if s.privileged)

    def list_accounts(self) -> dict[str, bool]:
        self.calls.append("list_accounts")
        return {n: s.enabled for n, s in self.accounts.items() if not s.privileged}

    def group_members(self, group_codes: Collection[str]) -> dict[str, frozenset[str]]:
        self.calls.append("group_members")
        if "group_members" in self.failures:
            raise self.failures["group_members"]
        held = {n.casefold(): s.groups & set(group_codes) for n, s in self.accounts.items()}
        return {name: frozenset(groups) for name, groups in held.items() if groups}

    def administrators_outside_privileged(self) -> frozenset[str]:
        self.calls.append("administrators_outside_privileged")
        return self.administrators
