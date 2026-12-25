"""Builds throw-away knowledge directories and the departments their ACLs refer to."""

from pathlib import Path

from sqlalchemy.orm import Session

from helpdesk.models.org import Department, Employee

DEPARTMENT_CODES = ("IT", "KT", "NS", "BGD")


def add_departments(session: Session) -> dict[str, Department]:
    rows = {code: Department(code=code, name=f"Phòng {code}") for code in DEPARTMENT_CODES}
    session.add_all(rows.values())
    session.flush()
    return rows


def add_employee(session: Session, code: str, department: Department) -> Employee:
    row = Employee(
        code=code,
        full_name=f"Employee {code}",
        email=f"{code.lower()}@endfield.local",
        department_id=department.id,
        title="Staff",
        role="employee",
        employment_status="active",
    )
    session.add(row)
    session.flush()
    return row


def write_doc(
    directory: Path,
    code: str,
    body: str = "# Tiêu đề\n\nNội dung mẫu.\n",
    *,
    visibility: str = "internal",
    audience: str | None = None,
    owner: str | None = None,
    title: str | None = None,
    name: str | None = None,
) -> Path:
    lines = [
        "---",
        f"code: {code}",
        f"title: {title or 'Tài liệu ' + code}",
        "kind: howto",
        f"visibility: {visibility}",
        f"owner: {owner or 'null'}",
        'version: "1.0"',
        "effective_date: 2026-01-01",
    ]
    if audience:
        lines.append(f"audience: {audience}")
    lines += ["---", body]
    path = directory / (name or f"{code.lower()}.md")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
