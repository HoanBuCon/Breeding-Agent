"""Fixture files (YAML) loaded through strict pydantic models, with cross-checks.

A typo in a fixture fails here, at load time, never as a half-seeded database.
"""

from pathlib import Path
from typing import Annotated, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from helpdesk.contract.enums import EmployeeRole
from helpdesk.models.enums import (
    AccountStatus,
    CatalogKind,
    CatalogPolicy,
    EmploymentStatus,
    LockReason,
    ResourceType,
    Sensitivity,
)

FIXTURE_DIR = Path(__file__).parent / "fixtures"
COMMON_GROUP = "GRP-RES-CHUNG"

_SUBCATEGORIES = {
    CatalogKind.SOFTWARE: {"install_request", "app_error", "license"},
    CatalogKind.HARDWARE: {"laptop", "monitor", "peripheral", "request_new"},
}

Tag = Literal[
    "director",
    "dept_head",
    "hr_head",
    "locked_failed_logins",
    "security_hold",
    "pre_hire",
    "terminated_account_active",
    "mover_old_access",
    "excess_access",
    "privileged_account",
    "no_device",
    "personal_email_device",
    "old_device_inactive",
    "offboarded",
    "inactive_resource_owner",
    "inactive_manager",
    "requester_is_owner",
]

EmployeeCode = Annotated[str, StringConstraints(pattern=r"^NV\d{4}$")]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def dept_group_code(department: str) -> str:
    return f"GRP-{department}-ALL"


class AccountSpec(_Strict):
    status: AccountStatus = AccountStatus.ACTIVE
    lock_reason: LockReason | None = None
    failed_logins: int = Field(default=0, ge=0)
    locked_for_minutes: int | None = Field(default=None, gt=0)
    privileged: bool = False
    password: bool = True
    disabled_days_ago: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        locked = self.status is AccountStatus.LOCKED
        if locked != (self.lock_reason is not None):
            raise ValueError("lock_reason is required exactly when status is locked")
        if self.lock_reason is LockReason.FAILED_LOGINS and self.locked_for_minutes is None:
            raise ValueError("a failed_logins lock needs locked_for_minutes (it expires)")
        if self.lock_reason is not LockReason.FAILED_LOGINS and self.locked_for_minutes:
            raise ValueError("only a failed_logins lock expires; security_hold never does")
        if (self.status is AccountStatus.DISABLED) != (self.disabled_days_ago is not None):
            raise ValueError("disabled_days_ago is required exactly when status is disabled")
        if self.status is AccountStatus.NOT_PROVISIONED and self.password:
            raise ValueError("a not_provisioned account has no password")
        return self


class PersonSpec(_Strict):
    """One employee. Persona codes are fixed: evaluation scenarios refer to them, so change a
    persona only by adding a new one (generated people continue after the last persona code).

    Defaults: active employee, active account with the demo password, one active phone device,
    memberships of the department group, the common group, the department baseline and
    ``groups``. Accounts that are neither active nor locked hold no memberships.
    ``*_days_ago``, ``starts_in_days`` and ``locked_for_minutes`` are relative to the Clock.
    ``tags`` name the intended state a persona shows; ``purpose`` documents why it exists.
    """

    code: EmployeeCode
    name: str = Field(min_length=3)
    department: str
    title: str
    role: EmployeeRole
    manager: EmployeeCode | None = None
    status: EmploymentStatus = EmploymentStatus.ACTIVE
    hired_days_ago: int | None = Field(default=None, ge=0)
    left_days_ago: int | None = Field(default=None, ge=0)
    starts_in_days: int | None = Field(default=None, gt=0)
    account: AccountSpec = AccountSpec()
    device: Literal["phone", "personal_email", "none"] = "phone"
    old_device: bool = False
    groups: list[str] = []
    tags: list[Tag] = []
    purpose: str = Field(min_length=10)

    @property
    def number(self) -> int:
        return int(self.code[2:])

    @model_validator(mode="after")
    def _dates_match_status(self) -> Self:
        pre_hire = self.status is EmploymentStatus.PRE_HIRE
        terminated = self.status is EmploymentStatus.TERMINATED
        if pre_hire != (self.starts_in_days is not None):
            raise ValueError("starts_in_days is required exactly for pre_hire")
        if pre_hire == (self.hired_days_ago is not None):
            raise ValueError("hired_days_ago is required exactly when not pre_hire")
        if terminated != (self.left_days_ago is not None):
            raise ValueError("left_days_ago is required exactly for terminated")
        return self


class ScenarioSpec(_Strict):
    """Something worth showing with one persona, for the demo page of people and rights."""

    person: EmployeeCode
    title: str
    signed_in: bool = True
    say: str | None = None
    steps: list[str] = []
    expect: str


class DepartmentSpec(_Strict):
    code: str
    name: str
    head: EmployeeCode
    baseline: list[str]
    generated: int = Field(ge=0)
    titles: list[str] = Field(min_length=1)


class ResourceSpec(_Strict):
    code: str
    name: str
    description: str
    type: ResourceType
    department: str | None
    owner: EmployeeCode
    sensitivity: Sensitivity
    group: str


class CatalogSpec(_Strict):
    code: str
    kind: CatalogKind
    name: str
    vendor: str
    aliases: str
    policy: CatalogPolicy
    policy_note: str
    subcategory: str
    limit_group: str | None = None
    owner: EmployeeCode | None = None

    @model_validator(mode="after")
    def _valid(self) -> Self:
        if self.subcategory not in _SUBCATEGORIES[self.kind]:
            raise ValueError(
                f"{self.code}: subcategory {self.subcategory!r} invalid for {self.kind}"
            )
        if self.kind is CatalogKind.HARDWARE and not self.limit_group:
            raise ValueError(f"{self.code}: hardware needs a limit_group (BR-10)")
        needs_approval = self.policy is CatalogPolicy.APPROVAL_REQUIRED
        if needs_approval and self.kind is CatalogKind.HARDWARE and self.owner is None:
            raise ValueError(f"{self.code}: hardware needing approval needs an owner approver")
        return self


class Fixtures(_Strict):
    departments: list[DepartmentSpec]
    personas: list[PersonSpec]
    resources: list[ResourceSpec]
    catalog: list[CatalogSpec]

    @property
    def last_persona_number(self) -> int:
        return max(p.number for p in self.personas)

    def resource_group_codes(self) -> list[str]:
        return [r.group for r in self.resources]

    @model_validator(mode="after")
    def _cross_references(self) -> Self:
        def unique(label: str, values: list[str]) -> set[str]:
            if len(set(values)) != len(values):
                raise ValueError(f"duplicate {label} codes")
            return set(values)

        departments = unique("department", [d.code for d in self.departments])
        people = {p.code: p for p in self.personas}
        unique("persona", [p.code for p in self.personas])
        unique("resource", [r.code for r in self.resources])
        unique("catalog", [c.code for c in self.catalog])
        groups = {dept_group_code(d) for d in departments} | set(self.resource_group_codes())
        unique("group", self.resource_group_codes())

        for dept in self.departments:
            head = people.get(dept.head)
            if head is None or head.department != dept.code:
                raise ValueError(
                    f"head {dept.head} of {dept.code} must be a persona of that department"
                )
            _known(dept.baseline, groups, f"baseline of {dept.code}")
        for person in self.personas:
            if person.department not in departments:
                raise ValueError(f"{person.code}: unknown department {person.department}")
            if person.manager is not None and person.manager not in people:
                raise ValueError(f"{person.code}: unknown manager {person.manager}")
            _known(person.groups, groups, person.code)
        for res in self.resources:
            if res.owner not in people:
                raise ValueError(f"{res.code}: unknown owner {res.owner}")
            if res.department is not None and res.department not in departments:
                raise ValueError(f"{res.code}: unknown department {res.department}")
        if COMMON_GROUP not in groups:
            raise ValueError(f"missing common group {COMMON_GROUP}")
        for item in self.catalog:
            if item.owner is not None and item.owner not in people:
                raise ValueError(f"{item.code}: unknown owner {item.owner}")
        return self


def _known(codes: list[str], known: set[str], where: str) -> None:
    unknown = [c for c in codes if c not in known]
    if unknown:
        raise ValueError(f"{where}: unknown groups {unknown}")


def _read(pattern: str) -> list[dict[str, object]]:
    """Concatenate the lists of every file matching ``pattern``, in file name order."""
    items: list[dict[str, object]] = []
    for path in sorted(FIXTURE_DIR.glob(pattern)):
        with path.open(encoding="utf-8") as handle:
            data = yaml.safe_load(handle)
        if not isinstance(data, list):
            raise ValueError(f"{path.name}: expected a list at the top level")
        items += data
    return items


def load_fixtures() -> Fixtures:
    return Fixtures.model_validate(
        {
            "departments": _read("departments.yaml"),
            "personas": _read("people/*.yaml"),
            "resources": _read("access.yaml"),
            "catalog": _read("catalog_*.yaml"),
        }
    )


def load_scenarios() -> list[ScenarioSpec]:
    return [ScenarioSpec.model_validate(item) for item in _read("demo_scenarios.yaml")]
