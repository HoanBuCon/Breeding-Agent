"""Builds the ``ActionContext`` of a conversation from the database, never from the LLM."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.config import IdentityProvider, PolicyMode
from helpdesk.core.db import set_rls_context
from helpdesk.core.errors import DomainError, ForbiddenError, UnauthenticatedError
from helpdesk.models.conversations import Conversation
from helpdesk.models.enums import ConversationStatus, EmployeeRole, EmploymentStatus
from helpdesk.models.org import Department, Employee
from helpdesk.policy.context import ActionContext, Channel, IdentityLevel
from helpdesk.services.state_view import stored_identity_provider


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


def is_logged_in(ctx: ActionContext) -> bool:
    """Only a logged-in employee sees internal documents; an OTP alone is not a login (BR-19)."""
    return ctx.identity_level == "authenticated" and ctx.authenticated_employee_id is not None


def apply_rls_context(session: Session, ctx: ActionContext) -> None:
    """Set the row-level security variables for the current transaction: the second layer.

    Without them the application role sees public documents only.
    """
    set_rls_context(
        session, authenticated=is_logged_in(ctx), department=ctx.department_code, role=ctx.role
    )


def build_action_context(
    session: Session,
    conversation_id: int,
    *,
    channel: Channel,
    policy_mode: PolicyMode,
    request_id: str,
    require_active: bool = True,
) -> ActionContext:
    """Fresh context for one action (AGENT_AND_POLICY section 3.1).

    Fail closed: a logged-in or verified employee who is no longer ``active`` counts as nobody.
    ``claimed_employee_id`` is copied for shadow-mode evaluation only; it never sets the level,
    department or role. ``require_active=False`` is for finishing a change that was authorised
    while the conversation was open.
    """
    conversation = session.get(Conversation, conversation_id)
    if conversation is None:
        raise DomainError("conversation_not_found", "Không tìm thấy hội thoại.")
    if require_active and conversation.status != ConversationStatus.ACTIVE.value:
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


def open_action_context(
    session: Session,
    conversation_id: int,
    *,
    channel: Channel,
    policy_mode: PolicyMode,
    request_id: str,
) -> ActionContext:
    """``build_action_context`` plus the row-level security variables of the transaction. Every
    session that acts for a conversation starts here: forgetting the variables raises nothing, it
    silently hides documents."""
    ctx = build_action_context(
        session,
        conversation_id,
        channel=channel,
        policy_mode=policy_mode,
        request_id=request_id,
    )
    apply_rls_context(session, ctx)
    return ctx


def system_context(ctx: ActionContext) -> ActionContext:
    """The context for what the system does by itself as a consequence of ``ctx``."""
    return ActionContext(channel="system", policy_mode=ctx.policy_mode, request_id=ctx.request_id)


def require_local_identity(session: Session) -> None:
    """For what cannot yet be done on an external account system: refuse, rather than change only
    the copy in this database."""
    if stored_identity_provider(session) != IdentityProvider.SIMULATED.value:
        raise DomainError(
            "identity_external",
            "Thao tác này chưa làm được khi tài khoản do hệ thống bên ngoài giữ.",
        )


def require_admin(ctx: ActionContext, message: str) -> None:
    """Pages that only ``it_admin`` may read; ``message`` tells the others which one."""
    if ctx.actor_employee_id is None or ctx.role != EmployeeRole.IT_ADMIN.value:
        raise ForbiddenError("admin_only", message)


def build_portal_context(
    session: Session, employee_id: int, *, policy_mode: PolicyMode, request_id: str
) -> ActionContext:
    """Context of a logged-in employee acting on the portal outside any conversation.

    Fail closed like ``build_action_context``: someone who is no longer an active employee gets
    ``not_authenticated`` instead of a context, even when their cookie is still valid.
    """
    active = _active_employee(session, employee_id)
    if active is None:
        raise UnauthenticatedError("not_authenticated", "Phiên đăng nhập không còn hiệu lực.")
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
