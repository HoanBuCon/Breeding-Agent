"""The people filter shared by the search boxes of the portal."""

from sqlalchemy import ColumnElement

from helpdesk.models.org import Employee
from helpdesk.services.text_search import matches


def person_matches(text: str) -> ColumnElement[bool]:
    """Part of the employee code or name, for the search boxes of the portal; never a pattern."""
    return matches(text, Employee.code, Employee.full_name)
