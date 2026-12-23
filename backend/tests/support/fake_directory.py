"""An external account system in memory: a lock after wrong passwords and a disabled flag that
are separate, groups, and a password that only this system knows.

``hook(operation, username, phase)`` is called before and after every call, so that a test can
make the process die or the system fail at that point. ``failures`` makes one operation raise.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from helpdesk.core.directory import DirectoryAccount, DirectoryError, DirectoryRejectedError

Hook = Callable[[str, str, str], None]

WRITES = (
    "clear_failed_logins",
    "set_temporary_password",
    "end_sessions",
    "add_to_group",
    "remove_from_group",
)


@dataclass
class Stored:
    enabled: bool = True
    locked_out: bool = False
    must_change_password: bool = False
    groups: set[str] = field(default_factory=set)
    password: str = "original-password"
    sessions: int = 1


class FakeDirectory:
    def __init__(self) -> None:
        self.accounts: dict[str, Stored] = {}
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
        if stored is None:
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
