"""Titles of the passages an answer cites, for the viewer who reads it (FR-CHAT-05, BR-19).

The marker ``[CODE#n]`` in an answer was checked against what the agent retrieved when the answer
was written (BR-20). Here it is looked up again for whoever reads the answer now: a document the
viewer may not read, or a marker that names nothing, gives no entry and nothing about it.
"""

from sqlalchemy import select, tuple_
from sqlalchemy.orm import Session

from agent67.knowledge.acl import allowed_document_ids
from agent67.models.documents import Document, DocumentChunk
from helpdesk.contract.agent_client import CitedPassage, DocumentScope
from helpdesk.core.passage_refs import split_ref


def resolve(session: Session, scope: DocumentScope, refs: list[str]) -> dict[str, CitedPassage]:
    """The passages of ``refs`` that exist and that ``scope`` may read, by ref."""
    wanted = {parts: ref for ref in refs if (parts := split_ref(ref)) is not None}
    if not wanted:
        return {}
    allowed = allowed_document_ids(session, scope)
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
