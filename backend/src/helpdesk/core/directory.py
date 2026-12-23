"""What Agent 67 asks of an external account system, in terms that belong to no vendor
(INTEGRATION_SRS 4 and 5, INTEGRATION TH-02). An adapter in ``helpdesk.integrations`` implements
``DirectoryAdapter``; the services only know this module.

Every call ends within ``CALL_TIMEOUT_SECONDS``, so that the lease on a pending operation outlives
it. Calls that write have the same effect when repeated. Error messages hold no secret.
"""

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
