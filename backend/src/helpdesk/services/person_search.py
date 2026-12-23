"""The people filter shared by the search boxes of the portal."""

from sqlalchemy import ColumnElement, or_

from helpdesk.models.org import Employee


def person_matches(text: str) -> ColumnElement[bool]:
    """Part of the employee code or name, for the search boxes of the portal; never a pattern."""
    wanted = text.strip()
    return or_(
        Employee.code.icontains(wanted, autoescape=True),
        Employee.full_name.icontains(wanted, autoescape=True),
    )
