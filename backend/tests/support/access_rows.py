"""A small company for the access and approval tests, committed for real with the owner session.

Departments: IT (head Carol), KT (head Bob, Alice's manager), KD (owner of the sensitive
resources) and BGD (director Dana). Resources cover every BR-07 route.
"""

from dataclasses import dataclass
from typing import Any

from company_rows import World, add_conversation, build_world
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.models.access import Group, GroupMembership, Resource
from helpdesk.models.conversations import Conversation
from helpdesk.models.itsm import ApprovalRequest
from helpdesk.models.org import Account, Department, Employee
from helpdesk.policy.context import ActionContext


@dataclass
class AccessWorld:
    world: World
    owner: Employee  # KD employee, owner of the KD resources
    director: Employee  # head of BGD
    kd: Department
    resources: dict[str, Resource]

    @property
    def alice(self) -> Employee:
        return self.world.alice

    @property
    def bob(self) -> Employee:
        return self.world.bob


def add_person(session: Session, code: str, department: Department, **kw: Any) -> Employee:
    values: dict[str, Any] = {
        "code": code,
        "full_name": f"Person {code}",
        "email": f"{code.lower()}@endfield.local",
        "department_id": department.id,
        "title": "Staff",
        "role": "employee",
        "employment_status": "active",
        **kw,
    }
    row = Employee(**values)
    session.add(row)
    session.flush()
    return row


def add_resource(
    session: Session, code: str, owner: Employee, department: Department | None, **kw: Any
) -> Resource:
    group = Group(code=f"GRP-RES-{code}", name=f"Group {code}", kind="resource_access")
    session.add(group)
    session.flush()
    values: dict[str, Any] = {
        "code": code,
        "name": f"Tài nguyên {code}",
        "description": "Tài nguyên thử nghiệm",
        "type": "file_share",
        "department_id": department.id if department else None,
        "owner_employee_id": owner.id,
        "sensitivity": "normal",
        "access_group_id": group.id,
        **kw,
    }
    row = Resource(**values)
    session.add(row)
    session.flush()
    return row


def build_access_world(session: Session) -> AccessWorld:
    world = build_world(session, locked=False)
    bgd = Department(code="BGD", name="Ban Giám đốc")
    kd = Department(code="KD", name="Kinh doanh")
    session.add_all([bgd, kd])
    session.flush()
    owner = add_person(session, "NV0101", kd)
    director = add_person(session, "NV0102", bgd, role="executive")
    world.alice.manager_id = world.bob.id
    world.bob.manager_id = director.id
    world.it.head_employee_id = world.carol.id
    bgd.head_employee_id = director.id
    world.kt.head_employee_id = world.bob.id
    owner.manager_id = director.id
    session.add(Account(employee_id=owner.id, username="owner", password_hash="x", status="active"))
    resources = {
        "KT-CHUNGTU": add_resource(session, "KT-CHUNGTU", world.bob, world.kt),
        "CHUNG": add_resource(session, "CHUNG", world.carol, None),
        "KD-HOPDONG": add_resource(session, "KD-HOPDONG", owner, kd, sensitivity="sensitive"),
        "KD-BAOGIA": add_resource(session, "KD-BAOGIA", owner, kd),
        "MB-HOTRO": add_resource(session, "MB-HOTRO", world.carol, world.it, type="shared_mailbox"),
        "KD-REPO": add_resource(session, "KD-REPO", owner, kd, type="repository"),
    }
    session.commit()
    return AccessWorld(world, owner, director, kd, resources)


def agent_login_ctx(employee: Employee, conversation: Conversation | None = None) -> ActionContext:
    """The agent channel for a logged-in employee (``request_access`` needs a login)."""
    return ActionContext(
        channel="agent",
        conversation_id=conversation.id if conversation else None,
        authenticated_employee_id=employee.id,
        identity_level="authenticated",
        source_key="source-1",
        role=employee.role,
    )


def portal_ctx(employee: Employee) -> ActionContext:
    return ActionContext(
        channel="portal",
        actor_employee_id=employee.id,
        authenticated_employee_id=employee.id,
        identity_level="authenticated",
        role=employee.role,
    )


def conversation_for(session: Session, employee: Employee, public_id: str = "c-1") -> Conversation:
    return add_conversation(session, public_id, authenticated=employee)


def memberships_of(session: Session, employee: Employee) -> list[GroupMembership]:
    session.expire_all()
    account = session.scalars(select(Account).where(Account.employee_id == employee.id)).one()
    return list(
        session.scalars(
            select(GroupMembership)
            .where(GroupMembership.account_id == account.id)
            .order_by(GroupMembership.id)
        )
    )


def approvals_of(session: Session) -> list[ApprovalRequest]:
    session.expire_all()
    return list(session.scalars(select(ApprovalRequest).order_by(ApprovalRequest.id)))
