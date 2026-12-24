"""What Agent 67 asks of an external account system, in terms that belong to no vendor
(INTEGRATION_SRS 4 and 5, INTEGRATION TH-02). An adapter in ``helpdesk.integrations`` implements
``DirectoryAdapter``; the services only know this module.

Every call ends within ``CALL_TIMEOUT_SECONDS``, so that the lease on a pending operation outlives
it. Calls that write have the same effect when repeated. Error messages hold no secret.
"""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Protocol

from helpdesk.core.errors import DomainError

CALL_TIMEOUT_SECONDS = 5  # NFR-INT-02


@dataclass(frozen=True)
class DirectoryAccount:
    """``locked_out`` means locked after wrong passwords; ``groups`` holds group codes."""

    enabled: bool
    locked_out: bool
    must_change_password: bool
    groups: frozenset[str]


@dataclass(frozen=True)
class NewDirectoryAccount:
    username: str
    employee_code: str
    full_name: str
    email: str


class DirectoryError(DomainError):
    def __init__(self, message: str) -> None:
        super().__init__(type(self).code_name, message)

    code_name = "directory_error"


class TemporaryDirectoryError(DirectoryError):
    """The same call may work later: a timeout, a server error, a change not visible yet."""

    code_name = "directory_temporary"


class UnreachableDirectoryError(TemporaryDirectoryError):
    code_name = "directory_unreachable"


class DirectoryRejectedError(DirectoryError):
    """The system refuses this request; sending it again does not help."""

    code_name = "directory_rejected"


class DirectoryAdapter(Protocol):
    """Where sign-in, lock state and groups are kept. Every method may raise
    ``DirectoryError``."""

    def read_account(self, username: str) -> DirectoryAccount: ...

    def clear_failed_logins(self, username: str) -> None:
        """Lift the lock that wrong passwords caused. Never enables a disabled account."""
        ...

    def set_temporary_password(self, username: str, password: str) -> None:
        """The user must change it at the next sign-in."""
        ...

    def end_sessions(self, username: str) -> None: ...

    def add_to_group(self, username: str, group_code: str) -> None: ...

    def remove_from_group(self, username: str, group_code: str) -> None: ...

    # Joiner, mover, leaver and the security hold act with rights of their own (SV-09..11, BR-04)

    def create_account(self, account: NewDirectoryAccount) -> None:
        """A disabled account under management, carrying the employee code. When the account is
        already there with that code nothing happens; a username or a code that belongs to
        somebody else is rejected."""
        ...

    def enable_account(self, username: str) -> None: ...

    def disable_account(self, username: str) -> None:
        """Also ends the sessions: they would come back to life when it is enabled again."""
        ...

    def require_password_change(self, username: str) -> None: ...

    def join_groups(self, username: str, group_codes: Collection[str]) -> None: ...

    def leave_groups(self, username: str, group_codes: Collection[str]) -> None: ...

    def leave_all_groups(self, username: str, known: Collection[str]) -> None:
        """Every business group of the account, those in ``known`` included. The account stays
        under management."""
        ...

    def set_password(self, username: str, password: str) -> None:
        """A lasting password. Only for demo data."""
        ...

    def inspect_account(self, username: str) -> DirectoryAccount:
        """``read_account`` with the account that may see everybody and change nothing. For
        privileged accounts only: every other read goes through ``read_account``."""
        ...

    def privileged_usernames(self) -> frozenset[str]:
        """Who the external system holds as privileged, casefolded."""
        ...

    def list_accounts(self) -> dict[str, bool]:
        """Username to enabled, of every account under management."""
        ...

    # Reconciliation (FR-IDP-12) reads with the account that sees everybody

    def group_members(self, group_codes: Collection[str]) -> dict[str, frozenset[str]]:
        """Casefolded username to those of ``group_codes`` it belongs to."""
        ...

    def administrators_outside_privileged(self) -> frozenset[str]:
        """Casefolded usernames that hold an administrative role over there without being held
        as privileged (INTEGRATION_SRS 4.3 item 8)."""
        ...
