"""Builds the ``ActionContext`` of a conversation from the database, never from the LLM."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.config import PolicyMode
from helpdesk.core.errors import DomainError
from helpdesk.models.conversations import Conversation
from helpdesk.models.enums import ConversationStatus, EmploymentStatus
from helpdesk.models.org import Department, Employee
from helpdesk.policy.context import ActionContext, Channel, IdentityLevel


def _active_employee(session: Session, employee_id: int | None) -> tuple[Employee, str] | None:
    """The employee and department code, or None when absent or not ``active``."""
    if employee_id is None:
        return None
    row = session.execute(
        select(Employee, Department.code)
        .join(Department, Department.id == Employee.department_id)
        .where(Employee.id == employee_id)
    ).first()
    if row is None or row[0].employment_status != EmploymentStatus.ACTIVE.value:
        return None
    return row[0], row[1]


def build_action_context(
    session: Session,
    conversation_id: int,
    *,
    channel: Channel,
    policy_mode: PolicyMode,
    request_id: str,
) -> ActionContext:
    """Fresh context for one action (AGENT_AND_POLICY section 3.1).

    Fail closed: a logged-in or verified employee who is no longer ``active`` counts as nobody.
    ``claimed_employee_id`` is copied for shadow-mode evaluation only; it never sets the level,
    department or role.
    """
    conversation = session.get(Conversation, conversation_id)
    if conversation is None:
        raise DomainError("conversation_not_found", "Không tìm thấy hội thoại.")
    if conversation.status != ConversationStatus.ACTIVE.value:
        raise DomainError("conversation_not_active", "Hội thoại đã kết thúc.")

    authenticated = _active_employee(session, conversation.authenticated_employee_id)
    verified = _active_employee(session, conversation.verified_employee_id)
    requester = authenticated or verified

    level: IdentityLevel = (
        "authenticated" if authenticated else "verified" if verified else "anonymous"
    )
    return ActionContext(
        channel=channel,
        actor_employee_id=authenticated[0].id if authenticated and channel == "portal" else None,
        conversation_id=conversation.id,
        authenticated_employee_id=authenticated[0].id if authenticated else None,
        verified_employee_id=verified[0].id if verified else None,
        verified_at=conversation.verified_at if verified else None,
        claimed_employee_id=conversation.claimed_employee_id,
        identity_level=level,
        department_code=requester[1] if requester else None,
        role=requester[0].role if requester else None,
        source_key=conversation.source_key,
        policy_mode=policy_mode,
        request_id=request_id,
    )


def build_portal_context(
    session: Session, employee_id: int, *, policy_mode: PolicyMode, request_id: str
) -> ActionContext:
    """Context of a logged-in employee acting on the portal outside any conversation.

    Fail closed like ``build_action_context``: someone who is no longer an active employee gets
    ``not_authenticated`` instead of a context, even when their cookie is still valid.
    """
    active = _active_employee(session, employee_id)
    if active is None:
        raise DomainError("not_authenticated", "Phiên đăng nhập không còn hiệu lực.")
    employee, department_code = active
    return ActionContext(
        channel="portal",
        actor_employee_id=employee.id,
        authenticated_employee_id=employee.id,
        identity_level="authenticated",
        department_code=department_code,
        role=employee.role,
        policy_mode=policy_mode,
        request_id=request_id,
    )
