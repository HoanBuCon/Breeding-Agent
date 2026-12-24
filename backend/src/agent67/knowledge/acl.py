"""Which documents a requester may read (BR-19), computed from the scope Core decided only."""

from sqlalchemy import ColumnElement, and_, exists, false, or_, select
from sqlalchemy.orm import Session

from agent67.models.documents import Document, DocumentAcl
from agent67.models.enums import PrincipalType, Visibility
from helpdesk.contract.agent_client import DocumentScope
from helpdesk.core.db import set_rls_context


def apply_scope(session: Session, scope: DocumentScope) -> None:
    """Set the row-level security variables for the current transaction: the second layer.

    Without them the application role sees public documents only.
    """
    set_rls_context(
        session,
        authenticated=scope.logged_in,
        department=scope.department_code,
        role=scope.role,
    )


def allowed_document_ids(session: Session, scope: DocumentScope) -> frozenset[int]:
    """Ids of the documents ``scope`` may read. Missing department or role means fewer, never
    more."""
    apply_scope(session, scope)
    visible = Document.visibility == Visibility.PUBLIC
    if scope.logged_in:
        visible = or_(
            visible,
            Document.visibility == Visibility.INTERNAL,
            and_(Document.visibility == Visibility.RESTRICTED, _acl_matches(scope)),
        )
    return frozenset(session.scalars(select(Document.id).where(visible)))


def _acl_matches(scope: DocumentScope) -> ColumnElement[bool]:
    matches: list[ColumnElement[bool]] = []
    if scope.department_code:
        matches.append(
            and_(
                DocumentAcl.principal_type == PrincipalType.DEPARTMENT,
                DocumentAcl.principal_value == scope.department_code,
            )
        )
    if scope.role:
        matches.append(
            and_(
                DocumentAcl.principal_type == PrincipalType.ROLE,
                DocumentAcl.principal_value == scope.role,
            )
        )
    if not matches:
        return false()
    return exists().where(DocumentAcl.document_id == Document.id, or_(*matches))
