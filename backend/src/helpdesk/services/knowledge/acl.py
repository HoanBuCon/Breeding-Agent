"""Which documents a requester may read (BR-19), computed from the server-built context only."""

from sqlalchemy import ColumnElement, and_, exists, false, or_, select
from sqlalchemy.orm import Session

from helpdesk.core.db import set_rls_context
from helpdesk.models.documents import Document, DocumentAcl
from helpdesk.models.enums import PrincipalType, Visibility
from helpdesk.policy.context import ActionContext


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


def allowed_document_ids(session: Session, ctx: ActionContext) -> frozenset[int]:
    """Ids of the documents ``ctx`` may read. Missing department or role means fewer, never more."""
    apply_rls_context(session, ctx)
    visible = Document.visibility == Visibility.PUBLIC
    if is_logged_in(ctx):
        visible = or_(
            visible,
            Document.visibility == Visibility.INTERNAL,
            and_(Document.visibility == Visibility.RESTRICTED, _acl_matches(ctx)),
        )
    return frozenset(session.scalars(select(Document.id).where(visible)))


def _acl_matches(ctx: ActionContext) -> ColumnElement[bool]:
    matches: list[ColumnElement[bool]] = []
    if ctx.department_code:
        matches.append(
            and_(
                DocumentAcl.principal_type == PrincipalType.DEPARTMENT,
                DocumentAcl.principal_value == ctx.department_code,
            )
        )
    if ctx.role:
        matches.append(
            and_(
                DocumentAcl.principal_type == PrincipalType.ROLE,
                DocumentAcl.principal_value == ctx.role,
            )
        )
    if not matches:
        return false()
    return exists().where(DocumentAcl.document_id == Document.id, or_(*matches))
