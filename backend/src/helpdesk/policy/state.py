"""Read-only view of the database that rules are allowed to see.

Rules depend on this Protocol, not on SQLAlchemy, so they can be tested with plain objects.
The SQL implementation lives in ``services/state_view.py``.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol


@dataclass(frozen=True, slots=True)
class EmployeeView:
    id: int
    code: str
    department_code: str
    role: str
    employment_status: str
    manager_id: int | None = None


@dataclass(frozen=True, slots=True)
class AccountView:
    employee_id: int
    status: str
    is_privileged: bool = False
    lock_reason: str | None = None
    account_id: int | None = None


@dataclass(frozen=True, slots=True)
class ResourceView:
    code: str
    type: str
    sensitivity: str
    owner_employee_id: int
    department_code: str | None = None  # None = company-wide


@dataclass(frozen=True, slots=True)
class ApprovalView:
    id: int
    requester_id: int
    approver_id: int
    status: str
    action_type: str = ""
    action_params: Mapping[str, Any] = field(default_factory=dict)
    action_hash: str = ""


class StateView(Protocol):
    """Counters take an inclusive ``since``."""

    def employee(self, employee_id: int) -> EmployeeView | None: ...

    def account(self, employee_id: int) -> AccountView | None: ...

    def account_by_id(self, account_id: int) -> AccountView | None: ...

    def resource(self, code: str) -> ResourceView | None: ...

    def approval(self, approval_id: int) -> ApprovalView | None: ...

    def department_head_id(self, department_code: str) -> int | None: ...

    def otp_sent_in_conversation(self, conversation_id: int) -> int: ...

    def otp_sent_by_source(self, source_key: str, since: datetime) -> int: ...

    def otp_failures_by_source(self, source_key: str, since: datetime) -> int: ...

    def otp_sent_to_employee(self, employee_id: int, since: datetime) -> int: ...

    def otp_failures_by_owner(self, employee_id: int, since: datetime) -> int:
        """Wrong codes typed by the logged-in employee about themselves (step-up) only."""
        ...

    def self_service_successes(self, employee_id: int, since: datetime) -> int:
        """Successful resets plus unlocks through the agent channel."""
        ...
