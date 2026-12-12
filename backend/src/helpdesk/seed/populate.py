"""Deterministic sample data (FR-ADM-01): ``populate`` writes the whole data set in one transaction.

Same seed, same clock time and same secret give identical rows, ids and hashes. Ids are
deterministic because rows are inserted in a fixed order into an empty database.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.errors import DomainError
from helpdesk.core.security import Secret, demo_phone_token, hash_password, hash_token
from helpdesk.models.access import Group, GroupMembership, Resource
from helpdesk.models.catalog import CatalogItem
from helpdesk.models.enums import AccountStatus, DeviceKind, GrantedVia, GroupKind
from helpdesk.models.org import Account, Department, Employee, RegisteredDevice
from helpdesk.seed.people import assign_usernames, generate_people
from helpdesk.seed.spec import COMMON_GROUP, Fixtures, PersonSpec, dept_group_code, load_fixtures

# Login is a local simulation: one shared, publicly documented password for every demo account.
# Never reuse it anywhere real.
DEMO_PASSWORD = "Demo@2026-helpdesk"  # noqa: S105
# A fixed salt makes the hash reproducible, which is acceptable only because the password is public.
_DEMO_SALT = b"helpdesk-demo-salt"
DEFAULT_SEED = 20260105
EMAIL_DOMAIN = "abc.local"

_ACTIVE_DEVICE_AGE_DAYS = 30
_OLD_DEVICE_MAX_AGE_DAYS = 400
_PASSWORD_AGE_DAYS = 60
_EXTENSION_BASE = 1000
# Operator code 000 does not exist, so these numbers cannot belong to anybody.
_ACTIVE_PHONE_SERIES = 0
_OLD_PHONE_SERIES = 1
_USABLE_ACCOUNT = (AccountStatus.ACTIVE, AccountStatus.LOCKED)
_OWNED_TABLES = (Department, Employee, Account, Group, Resource, CatalogItem)


class SeedError(DomainError):
    pass


@dataclass(frozen=True)
class _Plan:
    fixtures: Fixtures
    people: list[PersonSpec]
    usernames: dict[str, str]
    now: datetime
    secret: Secret

    def ago(self, days: int | None) -> datetime:
        return self.now - timedelta(days=days or 0)


def populate(
    engine: Engine, *, clock: Clock, secret: Secret, seed: int = DEFAULT_SEED
) -> dict[str, int]:
    """Seed an empty database as the owner role. Returns the row counts per kind."""
    fixtures = load_fixtures()
    people = [*fixtures.personas, *generate_people(fixtures, seed)]
    plan = _Plan(fixtures, people, assign_usernames(people), clock.now(), secret)
    with Session(engine, expire_on_commit=False) as session, session.begin():
        _require_empty(session)
        return _write_all(session, plan)


def _require_empty(session: Session) -> None:
    for model in _OWNED_TABLES:
        if session.scalar(select(func.count()).select_from(model)):
            raise SeedError(
                "database_not_empty", "refusing to seed a database that already has data"
            )


def _insert(session: Session, rows: list[Any]) -> None:
    session.add_all(rows)
    session.flush()  # the identity ids are assigned in list order


def _write_all(session: Session, plan: _Plan) -> dict[str, int]:
    departments = _insert_departments(session, plan)
    employees = _insert_employees(session, plan, departments)
    _link_managers_and_heads(session, plan, employees, departments)
    accounts = _insert_accounts(session, plan, employees)
    devices = _insert_devices(session, plan, employees)
    groups = _insert_groups(session, plan, departments)
    _insert_resources(session, plan, employees, departments, groups)
    memberships = _insert_memberships(session, plan, accounts, groups)
    _insert_catalog(session, plan, employees)
    return {
        "departments": len(departments),
        "employees": len(employees),
        "personas": len(plan.fixtures.personas),
        "accounts": len(accounts),
        "devices": devices,
        "groups": len(groups),
        "resources": len(plan.fixtures.resources),
        "memberships": memberships,
        "catalog_items": len(plan.fixtures.catalog),
    }


def _insert_departments(session: Session, plan: _Plan) -> dict[str, Department]:
    departments = {d.code: Department(code=d.code, name=d.name) for d in plan.fixtures.departments}
    _insert(session, list(departments.values()))
    return departments


def _employee_row(plan: _Plan, person: PersonSpec, department: Department) -> Employee:
    start = (
        plan.now + timedelta(days=person.starts_in_days)
        if person.starts_in_days is not None
        else plan.ago(person.hired_days_ago)
    )
    left = plan.ago(person.left_days_ago).date() if person.left_days_ago is not None else None
    return Employee(
        code=person.code,
        full_name=person.name,
        email=f"{plan.usernames[person.code]}@{EMAIL_DOMAIN}",
        department_id=department.id,
        title=person.title,
        role=person.role.value,
        employment_status=person.status.value,
        start_date=start.date(),
        end_date=left,
        phone_public=str(_EXTENSION_BASE + person.number),
    )


def _insert_employees(
    session: Session, plan: _Plan, departments: dict[str, Department]
) -> dict[str, Employee]:
    employees = {p.code: _employee_row(plan, p, departments[p.department]) for p in plan.people}
    _insert(session, list(employees.values()))
    return employees


def _link_managers_and_heads(
    session: Session,
    plan: _Plan,
    employees: dict[str, Employee],
    departments: dict[str, Department],
) -> None:
    """Managers and heads point at employees that did not exist yet when the rows were created."""
    for person in plan.people:
        if person.manager is not None:
            employees[person.code].manager_id = employees[person.manager].id
    for spec in plan.fixtures.departments:
        departments[spec.code].head_employee_id = employees[spec.head].id
    session.flush()


def _account_row(
    plan: _Plan, person: PersonSpec, employee: Employee, password_hash: str
) -> Account:
    spec = person.account
    locked_until = plan.now + timedelta(minutes=spec.locked_for_minutes or 0)
    return Account(
        employee_id=employee.id,
        username=plan.usernames[person.code],
        password_hash=password_hash if spec.password else None,
        status=spec.status.value,
        lock_reason=spec.lock_reason.value if spec.lock_reason else None,
        failed_login_count=spec.failed_logins,
        locked_until=locked_until if spec.locked_for_minutes else None,
        is_privileged=spec.privileged,
        password_changed_at=plan.ago(_PASSWORD_AGE_DAYS) if spec.password else None,
        disabled_at=plan.ago(spec.disabled_days_ago)
        if spec.disabled_days_ago is not None
        else None,
    )


def _insert_accounts(
    session: Session, plan: _Plan, employees: dict[str, Employee]
) -> dict[str, Account]:
    password_hash = hash_password(DEMO_PASSWORD, salt=_DEMO_SALT)  # argon2 is slow: hash once
    accounts = {
        p.code: _account_row(plan, p, employees[p.code], password_hash) for p in plan.people
    }
    _insert(session, list(accounts.values()))
    return accounts


def _phone_number(person: PersonSpec, series: int) -> str:
    return f"+84 000 {series:03d} {person.number:04d}"


def _old_device(plan: _Plan, person: PersonSpec, employee: Employee) -> RegisteredDevice:
    return RegisteredDevice(
        employee_id=employee.id,
        kind=DeviceKind.PHONE.value,
        address=_phone_number(person, _OLD_PHONE_SERIES),
        is_active=False,
        registered_at=plan.ago(min(person.hired_days_ago or 0, _OLD_DEVICE_MAX_AGE_DAYS)),
    )


def _active_device(plan: _Plan, person: PersonSpec, employee: Employee) -> RegisteredDevice:
    is_phone = person.device == "phone"
    address = (
        _phone_number(person, _ACTIVE_PHONE_SERIES)
        if is_phone
        else f"{plan.usernames[person.code]}.personal@example.invalid"
    )
    return RegisteredDevice(
        employee_id=employee.id,
        kind=(DeviceKind.PHONE if is_phone else DeviceKind.PERSONAL_EMAIL).value,
        address=address,
        phone_token_hash=hash_token(demo_phone_token(plan.secret, person.code)),
        is_active=True,
        registered_at=plan.ago(_ACTIVE_DEVICE_AGE_DAYS),
    )


def _insert_devices(session: Session, plan: _Plan, employees: dict[str, Employee]) -> int:
    devices: list[RegisteredDevice] = []
    for person in plan.people:
        if person.old_device:
            devices.append(_old_device(plan, person, employees[person.code]))
        if person.device != "none":
            devices.append(_active_device(plan, person, employees[person.code]))
    _insert(session, devices)
    return len(devices)


def _insert_groups(
    session: Session, plan: _Plan, departments: dict[str, Department]
) -> dict[str, Group]:
    groups = {
        dept_group_code(d.code): Group(
            code=dept_group_code(d.code),
            name=f"Toàn bộ {d.name}",
            kind=GroupKind.DEPARTMENT_DEFAULT.value,
            department_id=departments[d.code].id,
        )
        for d in plan.fixtures.departments
    }
    for resource in plan.fixtures.resources:
        groups[resource.group] = Group(
            code=resource.group,
            name=f"Quyền {resource.name}",
            kind=GroupKind.RESOURCE_ACCESS.value,
            department_id=departments[resource.department].id if resource.department else None,
        )
    _insert(session, list(groups.values()))
    return groups


def _insert_resources(
    session: Session,
    plan: _Plan,
    employees: dict[str, Employee],
    departments: dict[str, Department],
    groups: dict[str, Group],
) -> None:
    _insert(
        session,
        [
            Resource(
                code=r.code,
                name=r.name,
                description=r.description,
                type=r.type.value,
                department_id=departments[r.department].id if r.department else None,
                owner_employee_id=employees[r.owner].id,
                sensitivity=r.sensitivity.value,
                access_group_id=groups[r.group].id,
            )
            for r in plan.fixtures.resources
        ],
    )


def _wanted_group_codes(plan: _Plan, person: PersonSpec) -> list[str]:
    baseline = next(d.baseline for d in plan.fixtures.departments if d.code == person.department)
    wanted = [dept_group_code(person.department), COMMON_GROUP, *baseline, *person.groups]
    return list(dict.fromkeys(wanted))


def _insert_memberships(
    session: Session, plan: _Plan, accounts: dict[str, Account], groups: dict[str, Group]
) -> int:
    memberships = [
        GroupMembership(
            group_id=groups[code].id,
            account_id=accounts[person.code].id,
            granted_at=plan.ago(person.hired_days_ago),
            granted_via=GrantedVia.SEED.value,
        )
        for person in plan.people
        if person.account.status in _USABLE_ACCOUNT  # BR-12: no access without a usable account
        for code in _wanted_group_codes(plan, person)
    ]
    _insert(session, memberships)
    return len(memberships)


def _insert_catalog(session: Session, plan: _Plan, employees: dict[str, Employee]) -> None:
    _insert(
        session,
        [
            CatalogItem(
                code=c.code,
                kind=c.kind.value,
                name=c.name,
                vendor=c.vendor,
                aliases=c.aliases,
                policy=c.policy.value,
                policy_note=c.policy_note,
                subcategory=c.subcategory,
                limit_group=c.limit_group,
                owner_employee_id=employees[c.owner].id if c.owner else None,
            )
            for c in plan.fixtures.catalog
        ],
    )
