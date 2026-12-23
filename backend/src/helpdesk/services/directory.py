"""Company directory for the agent (BR-18): public facts about people, only for logged-in users.

What may leave: full name, department, title and internal email. Nothing about devices, account
state or access of other people. A lookup that matches too many people returns none of them, so
the directory cannot be listed by guessing short queries.
"""

from typing import Any

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.orm import Session

from helpdesk.core.errors import DomainError
from helpdesk.models.enums import EmploymentStatus
from helpdesk.models.org import Department, Employee
from helpdesk.policy.context import ActionContext
from helpdesk.services.knowledge.normalize import normalize

MIN_QUERY_CHARS = 3
MAX_QUERY_CHARS = 100
MAX_MATCHES = 5


def _login_required() -> DomainError:
    return DomainError("login_required", "Cần đăng nhập để tra cứu danh bạ.")


def get_profile(session: Session, ctx: ActionContext) -> dict[str, Any]:
    """The profile of the effective employee of the context, without any device."""
    employee_id = ctx.effective_employee_id
    if employee_id is None:
        raise _login_required()
    row = session.execute(
        select(Employee, Department.name)
        .join(Department, Department.id == Employee.department_id)
        .where(Employee.id == employee_id)
    ).one_or_none()
    if row is None:
        raise DomainError("employee_not_found", "Không tìm thấy hồ sơ nhân viên.")
    employee, department_name = row
    manager = session.get(Employee, employee.manager_id) if employee.manager_id else None
    return {
        "employee_code": employee.code,
        "full_name": employee.full_name,
        "email": employee.email,
        "department": department_name,
        "title": employee.title,
        "manager_name": manager.full_name if manager else None,
        "phone_public": employee.phone_public,
    }


def _local_part(email: str) -> str:
    return email.split("@", 1)[0]


def person_matches(text: str) -> ColumnElement[bool]:
    """Part of the employee code or name, for the search boxes of the portal; never a pattern."""
    wanted = text.strip()
    return or_(
        Employee.code.icontains(wanted, autoescape=True),
        Employee.full_name.icontains(wanted, autoescape=True),
    )


def lookup_directory(session: Session, ctx: ActionContext, query: str) -> dict[str, Any]:
    """Active colleagues whose name or email name contains every word of ``query``.

    Requires a logged-in requester (not only an OTP-verified one). Raises DomainError for a query
    that is too short. Matching is done in Python, ignoring diacritics, over the active staff.
    """
    if ctx.authenticated_employee_id is None:
        raise _login_required()
    words = normalize(query[:MAX_QUERY_CHARS]).split()
    if len("".join(words)) < MIN_QUERY_CHARS:
        raise DomainError(
            "query_too_short", f"Cần nhập ít nhất {MIN_QUERY_CHARS} ký tự của họ tên cần tìm."
        )
    rows = session.execute(
        select(Employee, Department.name)
        .join(Department, Department.id == Employee.department_id)
        .where(Employee.employment_status == EmploymentStatus.ACTIVE.value)
        .order_by(Employee.full_name)
    ).all()
    matches = [
        (employee, department)
        for employee, department in rows
        if all(
            word in normalize(f"{employee.full_name} {_local_part(employee.email)}")
            for word in words
        )
    ]
    if len(matches) > MAX_MATCHES:
        return {"match_count": len(matches), "too_many_matches": True, "matches": []}
    return {
        "match_count": len(matches),
        "too_many_matches": False,
        "matches": [
            {
                "full_name": employee.full_name,
                "department": department,
                "title": employee.title,
                "email": employee.email,
            }
            for employee, department in matches
        ],
    }
