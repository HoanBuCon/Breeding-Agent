"""The access company plus HR, default groups and a new hire, for joiner/mover/leaver tests."""

from dataclasses import dataclass

from access_rows import AccessWorld, add_person, build_access_world
from api_support import give_account
from company_rows import START
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.models.access import Group, GroupMembership
from helpdesk.models.org import Account, Department, Employee, RegisteredDevice

ALICE_GROUPS = ["GRP-KT-ALL", "GRP-RES-CHUNG", "GRP-RES-KD-BAOGIA", "GRP-RES-KT-CHUNGTU"]


@dataclass
class PeopleWorld:
    access: AccessWorld
    hr: Employee
    newcomer: Employee  # pre_hire in KD, registered phone, account not provisioned

    @property
    def alice(self) -> Employee:
        return self.access.alice

    @property
    def bob(self) -> Employee:
        return self.access.bob  # head of KT

    @property
    def carol(self) -> Employee:
        return self.access.world.carol  # IT admin, head of IT

    @property
    def owner(self) -> Employee:
        return self.access.owner  # KD, owns resources


def groups_of(session: Session, employee: Employee) -> list[str]:
    session.expire_all()
    return list(
        session.scalars(
            select(Group.code)
            .join(GroupMembership, GroupMembership.group_id == Group.id)
            .join(Account, Account.id == GroupMembership.account_id)
            .where(Account.employee_id == employee.id)
            .order_by(Group.code)
        )
    )


def join(session: Session, employee: Employee, codes: list[str]) -> None:
    account = session.scalars(select(Account).where(Account.employee_id == employee.id)).one()
    for group in session.scalars(select(Group).where(Group.code.in_(codes))):
        session.add(
            GroupMembership(
                group_id=group.id,
                account_id=account.id,
                granted_at=START,
                granted_via="seed",
            )
        )
    session.flush()


def build_people_world(session: Session) -> PeopleWorld:
    access = build_access_world(session)
    departments = {d.code: d for d in session.scalars(select(Department))}
    ns = Department(code="NS", name="Nhân sự")
    session.add(ns)
    session.flush()
    hr = add_person(session, "NV0301", ns, role="hr")
    newcomer = add_person(session, "NV0302", departments["KD"], employment_status="pre_hire")
    for code in ("KT", "KD", "NS"):
        department = departments.get(code, ns)
        session.add(
            Group(
                code=f"GRP-{code}-ALL",
                name=f"All {code}",
                kind="department_default",
                department_id=department.id,
            )
        )
    for resource in access.resources.values():
        group = session.get_one(Group, resource.access_group_id)
        group.department_id = resource.department_id
    session.add(Account(employee_id=newcomer.id, username="nv0302", status="not_provisioned"))
    session.add(
        RegisteredDevice(
            employee_id=newcomer.id,
            kind="phone",
            address="0900000302",
            is_active=True,
            registered_at=START,
        )
    )
    for employee in (access.alice, access.bob, access.world.carol, access.owner, hr):
        give_account(session, employee)
    join(session, access.alice, ALICE_GROUPS)
    session.commit()
    return PeopleWorld(access, hr, newcomer)
