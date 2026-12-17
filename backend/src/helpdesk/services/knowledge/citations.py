"""Titles of the passages an answer cites, for the viewer who reads it (FR-CHAT-05, BR-19).

The marker ``[CODE#n]`` in an answer was checked against what the agent retrieved when the answer
was written (BR-20). Here it is looked up again for whoever reads the answer now: a document the
viewer may not read, or a marker that names nothing, gives no entry and nothing about it.
"""

from dataclasses import dataclass

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from helpdesk.models.documents import Document, DocumentChunk
from helpdesk.policy.context import ActionContext
from helpdesk.services.knowledge.acl import allowed_document_ids

MAX_ORD_DIGITS = 9  # a longer number cannot name a passage, and must not reach the database


@dataclass(frozen=True, slots=True)
class CitedPassage:
    ref: str
    document_code: str
    ord: int
    document_title: str
    heading: str


def split_ref(ref: str) -> tuple[str, int] | None:
    """``("KB-001", 2)`` for ``KB-001#2``; None when it does not have that shape."""
    code, separator, number = ref.rpartition("#")
    if not separator or not code or not number.isascii() or not number.isdigit():
        return None
    if len(number) > MAX_ORD_DIGITS:
        return None
    return code, int(number)


def resolve(session: Session, ctx: ActionContext, refs: list[str]) -> dict[str, CitedPassage]:
    """The passages of ``refs`` that exist and that ``ctx`` may read, by ref."""
    wanted = {parts: ref for ref in refs if (parts := split_ref(ref)) is not None}
    if not wanted:
        return {}
    allowed = allowed_document_ids(session, ctx)
    if not allowed:
        return {}
    rows = session.execute(
        select(Document.code, DocumentChunk.ord, Document.title, DocumentChunk.heading_path)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            Document.id.in_(allowed),
            tuple_(Document.code, DocumentChunk.ord).in_(list(wanted)),
        )
    )
    return {
        wanted[(code, ordinal)]: CitedPassage(
            wanted[(code, ordinal)], code, ordinal, title, heading
        )
        for code, ordinal, title, heading in rows
    }
