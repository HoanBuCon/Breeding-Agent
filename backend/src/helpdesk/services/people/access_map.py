"""Who everybody is and what each may do, for the demo pages. It names accounts, locks and access
of every employee, so the caller must check DEMO_MODE."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.security import Secret, demo_phone_token
from helpdesk.models.access import Group, GroupMembership, Resource
from helpdesk.models.catalog import CatalogItem
from helpdesk.models.enums import CatalogPolicy
from helpdesk.models.org import Account, Department, Employee
from helpdesk.services.identity import phone


@dataclass(frozen=True, slots=True)
class PersonAccess:
    employee: Employee
    account: Account | None
    department: Department
    manager: Employee | None
    direct_reports: int
    phone_token: str | None
    memberships: list[tuple[Group, GroupMembership]]
    # What this person decides on as the owner (BR-08)
    owned_resources: list[Resource]
    owned_items: list[CatalogItem]


@dataclass(frozen=True, slots=True)
class AccessMap:
    departments: list[Department]
    people: list[PersonAccess]
    resources: list[Resource]


def access_map(session: Session, secret: Secret) -> AccessMap:
    employees = list(session.scalars(select(Employee).order_by(Employee.code)))
    by_id = {employee.id: employee for employee in employees}
    departments = list(session.scalars(select(Department).order_by(Department.id)))
    department_of = {department.id: department for department in departments}
    accounts = {account.employee_id: account for account in session.scalars(select(Account))}
    resources = list(session.scalars(select(Resource).order_by(Resource.code)))
    items = list(
        session.scalars(
            select(CatalogItem)
            .where(CatalogItem.policy == CatalogPolicy.APPROVAL_REQUIRED.value)
            .order_by(CatalogItem.name)
        )
    )
    memberships: dict[int, list[tuple[Group, GroupMembership]]] = {}
    for group, membership in session.execute(
        select(Group, GroupMembership)
        .join(GroupMembership, GroupMembership.group_id == Group.id)
        .order_by(Group.code)
    ):
        memberships.setdefault(membership.account_id, []).append((group, membership))
    tokens = {employee.id: demo_phone_token(secret, employee.code) for employee in employees}
    reachable = phone.reachable_tokens(session, list(tokens.values()))

    def person(employee: Employee) -> PersonAccess:
        account = accounts.get(employee.id)
        token = tokens[employee.id]
        return PersonAccess(
            employee=employee,
            account=account,
            department=department_of[employee.department_id],
            manager=by_id.get(employee.manager_id) if employee.manager_id else None,
            direct_reports=sum(e.manager_id == employee.id for e in employees),
            phone_token=token if token in reachable else None,
            memberships=memberships.get(account.id, []) if account else [],
            owned_resources=[r for r in resources if r.owner_employee_id == employee.id],
            owned_items=[i for i in items if i.owner_employee_id == employee.id],
        )

    return AccessMap(departments, [person(employee) for employee in employees], resources)
