"""Keyword retrieval over the documents a requester may read (FR-DOC-04, BR-19)."""

import logging
from collections.abc import Set
from dataclasses import dataclass
from functools import cache
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.models.documents import Document, DocumentChunk
from helpdesk.policy.context import ActionContext
from helpdesk.services.knowledge import bm25
from helpdesk.services.knowledge.acl import apply_rls_context
from helpdesk.services.knowledge.normalize import tokenize

logger = logging.getLogger(__name__)

RetrievalMode = Literal["bm25", "hybrid", "hybrid_rerank"]


@dataclass(frozen=True, slots=True)
class SearchHit:
    ref: str  # "<document code>#<chunk ord>", the citation key (BR-20)
    document_code: str
    ord: int
    title: str
    heading: str
    text: str
    score: float


@cache
def warn_mode_unavailable(mode: str) -> None:
    """Cached so the warning appears once per mode, not once per query."""
    logger.warning("retrieval mode %r is not available yet, falling back to bm25 (FR-DOC-07)", mode)


def search(
    session: Session,
    ctx: ActionContext,
    query: str,
    *,
    allowed_ids: Set[int],
    top_k: int,
    mode: RetrievalMode,
) -> list[SearchHit]:
    """Best ``top_k`` chunks for ``query``.

    ``allowed_ids`` comes from ``acl.allowed_document_ids`` and is mandatory (BR-19): candidates
    are filtered in SQL before ranking, and row-level security filters them again. BM25
    statistics are computed on those candidates only.
    """
    if top_k < 1:
        raise ValueError("top_k must be at least 1")
    if mode != "bm25":
        warn_mode_unavailable(mode)
    terms = tokenize(query)
    if not terms or not allowed_ids:
        return []
    apply_rls_context(session, ctx)
    candidates = _load_candidates(session, allowed_ids)
    ranked = bm25.rank(terms, [tokenize(chunk.text_norm) for chunk, _, _ in candidates])
    return [_hit(*candidates[index], score=score) for index, score in ranked[:top_k]]


def _load_candidates(
    session: Session, allowed_ids: Set[int]
) -> list[tuple[DocumentChunk, str, str]]:
    rows = session.execute(
        select(DocumentChunk, Document.code, Document.title)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(DocumentChunk.document_id.in_(allowed_ids))
        .order_by(Document.code, DocumentChunk.ord)
    )
    return [(chunk, code, title) for chunk, code, title in rows]


def _hit(chunk: DocumentChunk, code: str, title: str, *, score: float) -> SearchHit:
    return SearchHit(
        ref=f"{code}#{chunk.ord}",
        document_code=code,
        ord=chunk.ord,
        title=title,
        heading=chunk.heading_path,
        text=chunk.text,
        score=score,
    )
