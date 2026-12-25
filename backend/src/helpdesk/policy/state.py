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
class CatalogItemView:
    code: str
    kind: str
    name: str
    policy: str
    policy_note: str
    limit_group: str | None = None
    owner_employee_id: int | None = None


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

    def catalog_item(self, code: str) -> CatalogItemView | None: ...

    def approval(self, approval_id: int) -> ApprovalView | None: ...

    def ticket_desk(self) -> str:
        """Where IT works on tickets: ``core`` or the name of an external system."""
        ...

    def ticket_requester_id(self, ticket_id: int) -> int | None: ...

    def ticket_conversation_id(self, ticket_id: int) -> int | None: ...

    def department_head_id(self, department_code: str) -> int | None: ...

    def requests_in_limit_group(
        self,
        employee_id: int,
        limit_group: str,
        excluding_item_code: str,
        delivered_since: datetime,
    ) -> int:
        """Catalogue requests of the employee in ``limit_group`` that use up the limit: open
        ones and ones delivered since ``delivered_since``. Open requests for the item itself
        are left out; they are the same request asked again, not a second device."""
        ...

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
