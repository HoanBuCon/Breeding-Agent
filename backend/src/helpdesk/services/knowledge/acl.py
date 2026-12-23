"""Which documents a requester may read (BR-19), computed from the server-built context only."""

from sqlalchemy import ColumnElement, and_, exists, false, or_, select
from sqlalchemy.orm import Session

from helpdesk.models.documents import Document, DocumentAcl
from helpdesk.models.enums import PrincipalType, Visibility
from helpdesk.policy.context import ActionContext
from helpdesk.services.context import apply_rls_context, is_logged_in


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
