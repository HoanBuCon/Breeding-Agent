"""In-memory StateView and builders shared by the policy tests (no mocks)."""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from helpdesk.core.clock import FrozenClock
from helpdesk.policy.action_hash import action_hash
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.state import (
    AccountView,
    ApprovalView,
    CatalogItemView,
    EmployeeView,
    ResourceView,
)

NOW = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)

# People used across the tests.
IT_HEAD = 1
DIRECTOR = 2
KT_HEAD = 3
ALICE = 10  # KT employee, manager KT_HEAD
BOB = 11  # KT employee, manager KT_HEAD
CAROL = 20  # KD employee without manager
OWNER = 30  # KD, owner of resources


def account_id_of(employee_id: int) -> int:
    return employee_id * 10


def clock() -> FrozenClock:
    return FrozenClock(NOW)


@dataclass(frozen=True)
class GroupRequest:
    """A catalogue request that counts against a limit group; ``delivered_at`` None = open."""

    employee_id: int
    limit_group: str
    item_code: str
    delivered_at: datetime | None = None


@dataclass
class FakeState:
    employees: dict[int, EmployeeView] = field(default_factory=dict)
    accounts: dict[int, AccountView] = field(default_factory=dict)
    resources: dict[str, ResourceView] = field(default_factory=dict)
    approvals: dict[int, ApprovalView] = field(default_factory=dict)
    catalog_items: dict[str, CatalogItemView] = field(default_factory=dict)
    group_requests: list[GroupRequest] = field(default_factory=list)
    department_heads: dict[str, int] = field(default_factory=dict)
    conversation_otps: dict[int, int] = field(default_factory=dict)
    # Counters keep event timestamps so the 24h window is really applied.
    source_otps: dict[str, list[datetime]] = field(default_factory=dict)
    source_failures: dict[str, list[datetime]] = field(default_factory=dict)
    employee_otps: dict[int, list[datetime]] = field(default_factory=dict)
    owner_failures: dict[int, list[datetime]] = field(default_factory=dict)
    self_service: dict[int, list[datetime]] = field(default_factory=dict)
    since_args: list[tuple[str, datetime]] = field(default_factory=list)
    desk: str = "core"
    ticket_requesters: dict[int, int] = field(default_factory=dict)
    ticket_conversations: dict[int, int] = field(default_factory=dict)

    def ticket_desk(self) -> str:
        return self.desk

    def ticket_requester_id(self, ticket_id: int) -> int | None:
        return self.ticket_requesters.get(ticket_id)

    def ticket_conversation_id(self, ticket_id: int) -> int | None:
        return self.ticket_conversations.get(ticket_id)

    def employee(self, employee_id: int) -> EmployeeView | None:
        return self.employees.get(employee_id)

    def account(self, employee_id: int) -> AccountView | None:
        return self.accounts.get(employee_id)

    def account_by_id(self, account_id: int) -> AccountView | None:
        return next((a for a in self.accounts.values() if a.account_id == account_id), None)

    def resource(self, code: str) -> ResourceView | None:
        return self.resources.get(code)

    def approval(self, approval_id: int) -> ApprovalView | None:
        return self.approvals.get(approval_id)

    def catalog_item(self, code: str) -> CatalogItemView | None:
        return self.catalog_items.get(code)

    def requests_in_limit_group(
        self,
        employee_id: int,
        limit_group: str,
        excluding_item_code: str,
        delivered_since: datetime,
    ) -> int:
        def uses_up(request: GroupRequest) -> bool:
            if request.delivered_at is None:
                return request.item_code != excluding_item_code
            return request.delivered_at >= delivered_since

        return sum(
            1
            for request in self.group_requests
            if request.employee_id == employee_id
            and request.limit_group == limit_group
            and uses_up(request)
        )

    def department_head_id(self, department_code: str) -> int | None:
        return self.department_heads.get(department_code)

    def otp_sent_in_conversation(self, conversation_id: int) -> int:
        return self.conversation_otps.get(conversation_id, 0)

    def _count(self, name: str, events: list[datetime], since: datetime) -> int:
        self.since_args.append((name, since))
        return sum(1 for t in events if t >= since)

    def otp_sent_by_source(self, source_key: str, since: datetime) -> int:
        return self._count("source_sent", self.source_otps.get(source_key, []), since)

    def otp_failures_by_source(self, source_key: str, since: datetime) -> int:
        return self._count("source_failures", self.source_failures.get(source_key, []), since)

    def otp_sent_to_employee(self, employee_id: int, since: datetime) -> int:
        return self._count("employee_sent", self.employee_otps.get(employee_id, []), since)

    def otp_failures_by_owner(self, employee_id: int, since: datetime) -> int:
        return self._count("owner_failures", self.owner_failures.get(employee_id, []), since)

    def self_service_successes(self, employee_id: int, since: datetime) -> int:
        return self._count("self_service", self.self_service.get(employee_id, []), since)

    def add_employee(
        self,
        employee_id: int,
        department: str,
        *,
        manager_id: int | None = None,
        status: str = "active",
        role: str = "employee",
    ) -> None:
        self.employees[employee_id] = EmployeeView(
            id=employee_id,
            code=f"E{employee_id:03d}",
            department_code=department,
            role=role,
            employment_status=status,
            manager_id=manager_id,
        )

    def add_account(self, employee_id: int, **kw: object) -> None:
        self.accounts[employee_id] = AccountView(
            employee_id,
            "active",
            account_id=account_id_of(employee_id),
            **kw,  # type: ignore[arg-type]
        )

    def add_approval(
        self,
        approval_id: int = 1,
        *,
        requester: int = ALICE,
        approver: int = OWNER,
        status: str = "pending",
        resource_code: str = "R1",
        beneficiary: int | None = None,
        stored_hash: str | None = None,
        item_code: str | None = None,
    ) -> None:
        """A ``grant_access`` approval, or a ``fulfil_catalog_item`` one when ``item_code``."""
        who = requester if beneficiary is None else beneficiary
        if item_code is None:
            action_type = "grant_access"
            params: dict[str, object] = {
                "beneficiary_account_id": account_id_of(who),
                "resource_code": resource_code,
            }
        else:
            action_type = "fulfil_catalog_item"
            params = {"beneficiary_employee_id": who, "item_code": item_code}
        self.approvals[approval_id] = ApprovalView(
            approval_id,
            requester,
            approver,
            status,
            action_type=action_type,
            action_params=params,
            action_hash=stored_hash or action_hash(action_type, params),
        )

    def add_catalog_item(
        self,
        code: str,
        *,
        policy: str = "allowed",
        kind: str = "software",
        limit_group: str | None = None,
        owner: int | None = None,
        note: str = "Ghi chú.",
    ) -> None:
        self.catalog_items[code] = CatalogItemView(
            code, kind, f"Món {code}", policy, note, limit_group, owner
        )

    def add_resource(
        self,
        code: str,
        *,
        owner: int = OWNER,
        department: str | None = "KT",
        sensitivity: str = "normal",
        type_: str = "file_share",
    ) -> None:
        self.resources[code] = ResourceView(code, type_, sensitivity, owner, department)


def events_ago(*deltas: timedelta) -> list[datetime]:
    return [NOW - d for d in deltas]


def make_state() -> FakeState:
    s = FakeState()
    s.add_employee(IT_HEAD, "IT", role="it_admin")
    s.add_employee(DIRECTOR, "BGD", role="executive")
    s.add_employee(KT_HEAD, "KT", manager_id=DIRECTOR, role="dept_head")
    s.add_employee(ALICE, "KT", manager_id=KT_HEAD)
    s.add_employee(BOB, "KT", manager_id=KT_HEAD)
    s.add_employee(CAROL, "KD")
    s.add_employee(OWNER, "KD", manager_id=DIRECTOR)
    s.department_heads = {"IT": IT_HEAD, "BGD": DIRECTOR, "KT": KT_HEAD}
    for e in (ALICE, BOB, CAROL, OWNER):
        s.add_account(e)
    return s


def make_ctx(**kw: object) -> ActionContext:
    base: dict[str, object] = {"channel": "agent", "source_key": "src-1", "conversation_id": 1}
    base.update(kw)
    return ActionContext(**base)  # type: ignore[arg-type]


def verified_ctx(employee_id: int = ALICE, *, age: timedelta = timedelta(0), **kw: object):
    return make_ctx(
        verified_employee_id=employee_id,
        verified_at=NOW - age,
        identity_level="verified",
        **kw,
    )


def reset(target: int | None = ALICE) -> Action:
    return Action(type=ActionType.RESET_PASSWORD, target_employee_id=target)


def unlock(target: int | None = ALICE) -> Action:
    return Action(type=ActionType.UNLOCK_ACCOUNT, target_employee_id=target)


def start_verification(target: int | None = ALICE) -> Action:
    return Action(type=ActionType.START_VERIFICATION, target_employee_id=target)


def request_access(code: str = "R1") -> Action:
    return Action(type=ActionType.REQUEST_ACCESS, resource_code=code)


def request_catalog_item(code: str = "SW-1") -> Action:
    return Action(type=ActionType.REQUEST_CATALOG_ITEM, item_code=code)


def decide(approval_id: int = 1) -> Action:
    return Action(type=ActionType.DECIDE_APPROVAL, approval_id=approval_id)


def execute(approval_id: int = 1) -> Action:
    return Action(type=ActionType.EXECUTE_APPROVAL, approval_id=approval_id)


def system_ctx(**kw: object) -> ActionContext:
    return make_ctx(channel="system", conversation_id=None, source_key="", **kw)
