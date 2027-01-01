"""Who holds access to the resources a person owns (FR-ACCESS-06). Read only.

The rows are this system's memberships; with an external account system they are the copy that
reconciliation keeps up to date."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from helpdesk.models.access import GroupMembership, Resource
from helpdesk.models.org import Account, Department, Employee
from helpdesk.policy.context import ActionContext
from helpdesk.services.paging import MAX_PAGE_SIZE


def owns_resources(session: Session, ctx: ActionContext) -> bool:
    owned = select(Resource.id).where(Resource.owner_employee_id == ctx.actor_employee_id).limit(1)
    return session.scalars(owned).first() is not None


def list_owned_resources(session: Session, ctx: ActionContext) -> list[dict[str, Any]]:
    """Every resource the caller owns, with how many people hold it."""
    rows = session.execute(
        select(Resource.code, Resource.name, func.count(GroupMembership.id))
        .outerjoin(GroupMembership, GroupMembership.group_id == Resource.access_group_id)
        .where(Resource.owner_employee_id == ctx.actor_employee_id)
        .group_by(Resource.id)
        .order_by(Resource.name, Resource.code)
    ).all()
    return [
        {"resource_code": code, "resource_name": name, "holder_count": count}
        for code, name, count in rows
    ]


def list_holders(
    session: Session,
    ctx: ActionContext,
    *,
    resource_code: str | None = None,
    limit: int = MAX_PAGE_SIZE,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    """One row per person and owned resource, with the total before ``limit`` and ``offset``.
    A resource of another owner gives no rows, like one that does not exist."""
    conditions = [Resource.owner_employee_id == ctx.actor_employee_id]
    if resource_code is not None:
        conditions.append(Resource.code == resource_code.upper())
    held = (
        select(Resource, GroupMembership, Employee, Department.name.label("department_name"))
        .join(GroupMembership, GroupMembership.group_id == Resource.access_group_id)
        .join(Account, Account.id == GroupMembership.account_id)
        .join(Employee, Employee.id == Account.employee_id)
        .join(Department, Department.id == Employee.department_id)
        .where(*conditions)
    )
    total = session.execute(select(func.count()).select_from(held.subquery())).scalar_one()
    rows = session.execute(
        held.order_by(Resource.name, Resource.code, Employee.code)
        .limit(min(limit, MAX_PAGE_SIZE))
        .offset(offset)
    ).all()
    return [
        {
            "resource_code": resource.code,
            "resource_name": resource.name,
            "employee_code": employee.code,
            "employee_name": employee.full_name,
            "department_name": department_name,
            "granted_via": membership.granted_via,
            "granted_at": membership.granted_at,
            "expires_at": membership.expires_at,
        }
        for resource, membership, employee, department_name in rows
    ], total
