"""Approver selection for BR-08: primary -> direct manager -> head of BGD -> head of IT."""

from helpdesk.models.enums import EmploymentStatus
from helpdesk.policy.state import StateView

DIRECTOR_DEPARTMENT = "BGD"  # BR-08: the Director is the head of this department
IT_DEPARTMENT = "IT"


def _eligible(candidate_id: int | None, requester_id: int, state: StateView) -> bool:
    if candidate_id is None or candidate_id == requester_id:
        return False
    employee = state.employee(candidate_id)
    return employee is not None and employee.employment_status == EmploymentStatus.ACTIVE.value


def select_approver(primary_id: int | None, requester_id: int, state: StateView) -> int | None:
    """First eligible candidate in the chain, or None when nobody is left."""
    requester = state.employee(requester_id)
    candidates = (
        primary_id,
        requester.manager_id if requester else None,
        state.department_head_id(DIRECTOR_DEPARTMENT),
        state.department_head_id(IT_DEPARTMENT),
    )
    for candidate in candidates:
        if _eligible(candidate, requester_id, state):
            return candidate
    return None
