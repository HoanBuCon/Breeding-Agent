"""Retrieval over the documents a requester may read: BM25, vectors, fusion, reranking
(FR-DOC-04..07, BR-19, ADR-012).

Pipeline: the allowed document ids, then the candidate chunks under row-level security, then
BM25 (Python) and pgvector (exact cosine, SQL) each give their top ``SEARCH_DEPTH``, reciprocal
rank fusion keeps ``FUSED_DEPTH``, and the reranker orders those. Everything before the
reranker sees allowed chunks only, and so does the reranker.
"""

import logging
from collections.abc import Sequence, Set
from dataclasses import dataclass
from functools import cache
from typing import Literal

from sqlalchemy import ColumnElement, select
from sqlalchemy.orm import Session

from helpdesk.core.config import RetrievalModeName
from helpdesk.core.retrieval import Embedder, Reranker, RetrievalModels
from helpdesk.models.documents import Document, DocumentChunk
from helpdesk.policy.context import ActionContext
from helpdesk.services.knowledge import bm25
from helpdesk.services.knowledge.acl import apply_rls_context
from helpdesk.services.knowledge.fusion import reciprocal_rank_fusion
from helpdesk.services.knowledge.normalize import tokenize
from helpdesk.services.knowledge.passages import passage_text

logger = logging.getLogger(__name__)

RetrievalMode = RetrievalModeName
FallbackReason = Literal["no_embedder", "no_reranker", "missing_vectors"]

SEARCH_DEPTH = 30  # per ranking (BM25, vectors) before fusion
FUSED_DEPTH = 20  # what the reranker reads, and the longest list hybrid returns

_FALLBACK_MESSAGES: dict[FallbackReason, str] = {
    "no_embedder": (
        "no embedding model is loaded (uv sync --extra rag, helpdesk-admin fetch-models)"
    ),
    "no_reranker": "no reranker is loaded (uv sync --extra rag, helpdesk-admin fetch-models)",
    "missing_vectors": (
        "some chunks readable by the requester have no vector from the loaded embedder "
        "(helpdesk-admin ingest-docs)"
    ),
}


@dataclass(frozen=True, slots=True)
class SearchHit:
    """``score`` is the value of the last stage that ran; the per-stage values are ``None`` for
    a stage that did not run or did not rank this chunk in its top ``SEARCH_DEPTH``."""

    ref: str  # "<document code>#<chunk ord>", the citation key (BR-20)
    document_code: str
    ord: int
    title: str
    heading: str
    text: str
    score: float
    bm25: float | None = None
    dense: float | None = None
    rrf: float | None = None
    rerank: float | None = None


@dataclass(frozen=True, slots=True)
class SearchResult:
    """``mode`` is the mode that really ran, which differs from the requested one after a
    fallback."""

    hits: list[SearchHit]
    mode: RetrievalMode


@dataclass(frozen=True, slots=True)
class _Chunk:
    id: int
    ref: str
    document_code: str
    ord: int
    title: str
    heading: str
    text: str
    text_norm: str
    embedded_by: str | None  # ``embedding_model`` when a vector is stored, else None


@cache
def warn_fallback(reason: FallbackReason) -> None:
    """Cached so each reason is logged once, not once per query. No document names: the
    reason may depend on documents only some requesters may read."""
    logger.warning("retrieval falls back to bm25: %s (FR-DOC-07)", _FALLBACK_MESSAGES[reason])


def missing_models(
    mode: RetrievalMode, models: RetrievalModels
) -> list[Literal["embedder", "reranker"]]:
    """Models ``mode`` needs and ``models`` lacks."""
    missing: list[Literal["embedder", "reranker"]] = []
    if mode != "bm25" and models.embedder is None:
        missing.append("embedder")
    if mode == "hybrid_rerank" and models.reranker is None:
        missing.append("reranker")
    return missing


def embed_query(mode: RetrievalMode, query: str, models: RetrievalModels) -> list[float] | None:
    """The query vector, or None when ``mode`` or ``models`` do not use one. Compute it before
    opening a database transaction and pass it to ``search`` as ``query_vector``."""
    if mode == "bm25" or models.embedder is None or not tokenize(query):
        return None
    return models.embedder.embed_query(query)


def search(
    session: Session,
    ctx: ActionContext,
    query: str,
    *,
    allowed_ids: Set[int],
    top_k: int,
    mode: RetrievalMode,
    models: RetrievalModels = RetrievalModels(),  # noqa: B008 - immutable
    query_vector: Sequence[float] | None = None,
) -> SearchResult:
    """Best ``top_k`` chunks for ``query``.

    ``allowed_ids`` comes from ``acl.allowed_document_ids`` and is mandatory (BR-19): candidates
    are filtered in SQL before ranking, and row-level security filters them again. BM25
    statistics are computed on those candidates only. When a model the mode needs is missing,
    or a readable chunk has no vector from this embedder, the search runs as bm25 (FR-DOC-07);
    whether vectors are missing is decided from the readable chunks only, so it cannot reveal
    anything about documents the requester may not read.
    """
    if top_k < 1:
        raise ValueError("top_k must be at least 1")
    used = _mode_with_models(mode, models)
    terms = tokenize(query)
    if not terms or not allowed_ids:
        return SearchResult([], used)
    apply_rls_context(session, ctx)
    chunks = _load_chunks(session, allowed_ids)
    if used != "bm25" and not _all_embedded_by(chunks, models.embedder):
        warn_fallback("missing_vectors")
        used = "bm25"
    ranked = bm25.rank(terms, [tokenize(chunk.text_norm) for chunk in chunks])
    if used == "bm25":
        return SearchResult(
            [_hit(chunks[i], score, bm25=score) for i, score in ranked[:top_k]], used
        )
    embedder = _present(models.embedder)
    vector = query_vector if query_vector is not None else embedder.embed_query(query)
    dense = _dense_ranking(session, allowed_ids, embedder.name, vector, chunks)
    bm25_scores = dict(ranked[:SEARCH_DEPTH])
    fused = reciprocal_rank_fusion([list(bm25_scores), [i for i, _ in dense]])[:FUSED_DEPTH]
    dense_scores = dict(dense)
    fused_scores = dict(fused)
    if used == "hybrid":
        return SearchResult(
            [
                _hit(
                    chunks[i],
                    score,
                    bm25=bm25_scores.get(i),
                    dense=dense_scores.get(i),
                    rrf=score,
                )
                for i, score in fused[:top_k]
            ],
            used,
        )
    reranked = _rerank(_present(models.reranker), query, chunks, [i for i, _ in fused])
    return SearchResult(
        [
            _hit(
                chunks[i],
                score,
                bm25=bm25_scores.get(i),
                dense=dense_scores.get(i),
                rrf=fused_scores[i],
                rerank=score,
            )
            for i, score in reranked[:top_k]
        ],
        used,
    )


def read_section(
    session: Session,
    ctx: ActionContext,
    *,
    allowed_ids: Set[int],
    document_code: str,
    heading: str,
) -> list[SearchHit]:
    """Every chunk under one heading of one document, in order (FR-DOC-08).

    ``allowed_ids`` and row-level security apply as in ``search`` (BR-19): a document outside them
    gives an empty list. Nothing was ranked, so every score is zero.
    """
    apply_rls_context(session, ctx)
    chunks = _load_chunks(
        session,
        allowed_ids,
        Document.code == document_code,
        DocumentChunk.heading_path == heading,
    )
    return [_hit(chunk, 0.0) for chunk in chunks]


def _present[T: Embedder | Reranker](model: T | None) -> T:
    if model is None:
        raise RuntimeError("a model checked at the start of the search is missing")
    return model


def _mode_with_models(mode: RetrievalMode, models: RetrievalModels) -> RetrievalMode:
    missing = missing_models(mode, models)
    for model in missing:
        warn_fallback("no_embedder" if model == "embedder" else "no_reranker")
    return "bm25" if missing else mode


def _all_embedded_by(chunks: list[_Chunk], embedder: Embedder | None) -> bool:
    return embedder is not None and all(chunk.embedded_by == embedder.name for chunk in chunks)


def _load_chunks(
    session: Session, allowed_ids: Set[int], *only: ColumnElement[bool]
) -> list[_Chunk]:
    """Sorted by (document code, ord): the list position is the tie-break of every stage."""
    rows = session.execute(
        select(
            DocumentChunk.id,
            Document.code,
            DocumentChunk.ord,
            Document.title,
            DocumentChunk.heading_path,
            DocumentChunk.text,
            DocumentChunk.text_norm,
            DocumentChunk.embedding.is_not(None),
            DocumentChunk.embedding_model,
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(DocumentChunk.document_id.in_(allowed_ids), *only)
        .order_by(Document.code, DocumentChunk.ord)
    )
    return [
        _Chunk(
            id=chunk_id,
            ref=f"{code}#{ord_}",
            document_code=code,
            ord=ord_,
            title=title,
            heading=heading,
            text=text,
            text_norm=text_norm,
            embedded_by=model if has_vector else None,
        )
        for chunk_id, code, ord_, title, heading, text, text_norm, has_vector, model in rows
    ]


def _dense_ranking(
    session: Session,
    allowed_ids: Set[int],
    embedder_name: str,
    vector: Sequence[float],
    chunks: list[_Chunk],
) -> list[tuple[int, float]]:
    """(chunk index, cosine similarity) best first: exact scan, never an approximate index."""
    distance = DocumentChunk.embedding.cosine_distance(list(vector))
    rows = session.execute(
        select(DocumentChunk.id, distance)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.document_id.in_(allowed_ids),
            DocumentChunk.embedding_model == embedder_name,
        )
        .order_by(distance, Document.code, DocumentChunk.ord)
        .limit(SEARCH_DEPTH)
    )
    index_of = {chunk.id: index for index, chunk in enumerate(chunks)}
    # A document re-ingested between the two queries has new chunk ids: those rows are skipped
    return [
        (index_of[chunk_id], 1.0 - float(value)) for chunk_id, value in rows if chunk_id in index_of
    ]


def _rerank(
    reranker: Reranker, query: str, chunks: list[_Chunk], indexes: list[int]
) -> list[tuple[int, float]]:
    passages = [passage_text(chunks[i].title, chunks[i].heading, chunks[i].text) for i in indexes]
    scores = reranker.score(query, passages)
    if len(scores) != len(indexes):
        raise ValueError("the reranker returned a wrong number of scores")
    order = sorted(range(len(indexes)), key=lambda position: (-scores[position], position))
    return [(indexes[position], float(scores[position])) for position in order]


def _hit(chunk: _Chunk, score: float, **stages: float | None) -> SearchHit:
    return SearchHit(
        ref=chunk.ref,
        document_code=chunk.document_code,
        ord=chunk.ord,
        title=chunk.title,
        heading=chunk.heading,
        text=chunk.text,
        score=score,
        **stages,
    )
