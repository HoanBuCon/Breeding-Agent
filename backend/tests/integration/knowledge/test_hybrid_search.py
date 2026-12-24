"""Hybrid retrieval with fake models: permissions at every stage, fusion, depth, fallback."""

import logging
from collections.abc import Callable
from pathlib import Path

import pytest
from contexts import ACCOUNTANT, ANONYMOUS, HR_STAFF
from knowledge_corpus import add_departments, write_doc
from retrieval_fakes import FakeEmbedder, FakeReranker, fake_models
from sqlalchemy import update
from sqlalchemy.orm import Session

from helpdesk.core.clock import FrozenClock
from helpdesk.core.retrieval import RetrievalModels
from helpdesk.models.documents import Document, DocumentChunk
from helpdesk.policy.context import ActionContext
from helpdesk.services.knowledge import search as search_module
from helpdesk.services.knowledge.acl import allowed_document_ids
from helpdesk.services.knowledge.ingest import embed_chunks, ingest_knowledge
from helpdesk.services.knowledge.search import (
    FUSED_DEPTH,
    SEARCH_DEPTH,
    SearchResult,
    search,
)

pytestmark = pytest.mark.db

SECRET_MARK = "SECRETMARK"
SECRET_BODY = f"# Lương\n\n## Bí mật\n\n{SECRET_MARK} vpn vpn vpn vpn vpn vpn vpn vpn\n"
KB_PUBLIC = "# Mật khẩu\n\n## Quên mật khẩu\n\nĐặt lại mật khẩu ở cổng tự phục vụ.\n"
KB_INTERNAL = "# VPN\n\nCài vpn bằng ứng dụng của công ty.\n"


@pytest.fixture(autouse=True)
def fresh_fallback_warnings() -> None:
    search_module.warn_fallback.cache_clear()


@pytest.fixture
def knowledge(owner_session: Session, tmp_path: Path, frozen_clock: FrozenClock) -> Path:
    add_departments(owner_session)
    write_doc(tmp_path, "KB-001", KB_PUBLIC, visibility="public")
    write_doc(tmp_path, "KB-002", KB_INTERNAL, visibility="internal")
    write_doc(
        tmp_path, "CS-001", SECRET_BODY, visibility="restricted", audience="[{department: NS}]"
    )
    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)
    owner_session.commit()
    return tmp_path


@pytest.fixture
def models(
    owner_session: Session, knowledge: Path
) -> tuple[RetrievalModels, FakeEmbedder, FakeReranker]:
    result = fake_models()
    embed_chunks(owner_session, result[1])
    owner_session.commit()
    return result


Run = Callable[..., SearchResult]


def runner(db_session: Session) -> Run:
    def run(ctx: ActionContext, query: str, **kwargs) -> SearchResult:
        allowed = allowed_document_ids(db_session, ctx)
        options = {"top_k": 5, "mode": "hybrid", **kwargs}
        return search(db_session, ctx, query, allowed_ids=allowed, **options)

    return run


@pytest.fixture
def run(session: Session) -> Run:
    return runner(session)


def refs(result: SearchResult) -> list[str]:
    return [hit.ref for hit in result.hits]


@pytest.mark.parametrize("layer", ["sql filter and row-level security", "sql filter alone"])
def test_a_forbidden_document_that_is_the_nearest_vector_never_appears_nor_reaches_the_reranker(
    layer: str, session: Session, owner_session: Session, models, knowledge
) -> None:
    retrieval, _, reranker = models
    # The owner role is not subject to row-level security: only the SQL filter protects there
    run = runner(session if layer.startswith("sql filter and") else owner_session)

    result = run(ACCOUNTANT, "vpn", mode="hybrid_rerank", models=retrieval, top_k=10)

    assert result.mode == "hybrid_rerank"
    assert refs(result)
    assert not any(ref.startswith("CS-001") for ref in refs(result))
    assert not any(SECRET_MARK in passage for passage in reranker.received_passages)


def test_the_same_forbidden_document_is_the_nearest_vector_for_its_own_audience(
    run: Run, models
) -> None:
    retrieval, _, _ = models

    result = run(HR_STAFF, "vpn", models=retrieval)

    assert refs(result)[0] == "CS-001#1"


def test_an_anonymous_requester_only_gets_public_documents_in_every_hybrid_mode(
    run: Run, models
) -> None:
    retrieval, _, reranker = models

    for mode in ("hybrid", "hybrid_rerank"):
        result = run(ANONYMOUS, "vpn mật khẩu", mode=mode, models=retrieval)
        assert {ref.split("#")[0] for ref in refs(result)} == {"KB-001"}

    for passage in reranker.received_passages:
        assert "Cài vpn" not in passage and SECRET_MARK not in passage


def test_the_reranker_decides_the_final_order_and_receives_the_query(
    run: Run, owner_session: Session, knowledge: Path
) -> None:
    retrieval, embedder, _ = fake_models()
    embed_chunks(owner_session, embedder)
    owner_session.commit()
    favourite = FakeReranker(boosts={"Cài vpn": 50.0})
    retrieval = RetrievalModels(embedder, favourite)

    result = run(ACCOUNTANT, "mật khẩu vpn", mode="hybrid_rerank", models=retrieval)

    assert refs(result)[0] == "KB-002#1"
    assert favourite.calls[0][0] == "mật khẩu vpn"
    assert result.hits[0].rerank == max(h.rerank or 0 for h in result.hits)


@pytest.fixture
def crowded(owner_session: Session, tmp_path: Path, frozen_clock: FrozenClock):
    """Three groups so that the keyword and vector rankings disagree: thirty short chunks that
    win by words (KB-001), thirty near-pure vpn chunks that win by vector (KB-003), and one
    very long chunk that ties the vector ranking (KB-002 sorts first) and that the words rank
    last."""
    add_departments(owner_session)
    words = "".join(f"## Mục {n}\n\nvpn luong\n\n" for n in range(30))
    write_doc(tmp_path, "KB-001", f"# Từ khóa\n\n{words}", visibility="public")
    filler = " ".join(f"chữ{n}" for n in range(20))
    vectors = "".join(f"## Mục {n}\n\nvpn {filler}\n\n" for n in range(30))
    write_doc(tmp_path, "KB-003", f"# Vector\n\n{vectors}", visibility="public")
    long_filler = " ".join(f"dài{n}" for n in range(400))
    write_doc(tmp_path, "KB-002", f"# Xa\n\nvpn {long_filler}\n", visibility="public")
    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)
    embedder = FakeEmbedder(["vpn", "luong"])
    embed_chunks(owner_session, embedder)
    owner_session.commit()
    return RetrievalModels(embedder, FakeReranker())


def test_the_reranker_reads_at_most_twenty_candidates_and_hybrid_returns_at_most_twenty(
    run: Run, crowded: RetrievalModels
) -> None:
    hybrid = run(ANONYMOUS, "vpn", mode="hybrid", models=crowded, top_k=50)
    reranked = run(ANONYMOUS, "vpn", mode="hybrid_rerank", models=crowded, top_k=50)

    assert len(hybrid.hits) == FUSED_DEPTH
    assert len(reranked.hits) == FUSED_DEPTH
    assert crowded.reranker is not None
    assert len(crowded.reranker.calls[0][1]) == FUSED_DEPTH  # type: ignore[attr-defined]


def test_a_chunk_ranked_below_the_keyword_depth_is_found_by_its_vector_alone(
    run: Run, crowded: RetrievalModels
) -> None:
    hit = next(
        h for h in run(ANONYMOUS, "vpn", models=crowded, top_k=20).hits if h.ref == "KB-002#1"
    )

    assert hit.bm25 is None
    assert hit.dense is not None


@pytest.fixture
def tied(owner_session: Session, tmp_path: Path, frozen_clock: FrozenClock):
    """Three documents with identical text; the last code is ingested first so ids and codes
    sort differently."""
    add_departments(owner_session)
    body = "# Giống\n\nCài vpn bằng ứng dụng.\n"
    write_doc(tmp_path, "KB-012", body, visibility="public", title="Giống nhau")
    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)
    for code in ("KB-011", "KB-010"):
        write_doc(tmp_path, code, body, visibility="public", title="Giống nhau")
    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)
    embedder = FakeEmbedder(["vpn"])
    embed_chunks(owner_session, embedder)
    owner_session.commit()
    return RetrievalModels(embedder, FakeReranker())


def test_equal_scores_are_ordered_by_document_code_and_stay_that_way(
    run: Run, tied: RetrievalModels
) -> None:
    for mode in ("bm25", "hybrid", "hybrid_rerank"):
        first = run(ANONYMOUS, "vpn", mode=mode, models=tied)
        second = run(ANONYMOUS, "vpn", mode=mode, models=tied)

        assert refs(first) == ["KB-010#1", "KB-011#1", "KB-012#1"]
        assert first == second


def test_a_readable_chunk_without_a_vector_makes_the_search_run_as_bm25(
    run: Run, models, owner_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    retrieval, _, _ = models
    owner_session.execute(
        update(DocumentChunk).where(DocumentChunk.text.contains("Cài vpn")).values(embedding=None)
    )
    owner_session.commit()

    with caplog.at_level(logging.WARNING):
        result = run(ACCOUNTANT, "mật khẩu", models=retrieval)

    assert result.mode == "bm25"
    assert "have no vector" in caplog.text


def test_vectors_of_another_embedder_count_as_missing(run: Run, models) -> None:
    other = RetrievalModels(FakeEmbedder(["vpn", "luong", "mat khau"], name="fake-embedder/2"))

    assert run(ACCOUNTANT, "mật khẩu", models=other).mode == "bm25"


def test_a_chunk_the_requester_cannot_read_does_not_decide_the_mode_nor_the_warning(
    run: Run, models, owner_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    retrieval, _, _ = models
    restricted = (
        owner_session.query(Document.id).filter(Document.code == "CS-001").scalar_subquery()
    )
    owner_session.execute(
        update(DocumentChunk).where(DocumentChunk.document_id == restricted).values(embedding=None)
    )
    owner_session.commit()

    with caplog.at_level(logging.WARNING):
        outsider = run(ACCOUNTANT, "mật khẩu", models=retrieval)
        anonymous = run(ANONYMOUS, "mật khẩu", models=retrieval)
        audience = run(HR_STAFF, "mật khẩu", models=retrieval)

    assert (outsider.mode, anonymous.mode) == ("hybrid", "hybrid")
    assert audience.mode == "bm25"
    assert caplog.text.count("have no vector") == 1


def test_forbidden_chunks_do_not_use_up_the_vector_ranking(
    owner_session: Session, tmp_path: Path, frozen_clock: FrozenClock
) -> None:
    """Scope is applied before the cut at ``SEARCH_DEPTH``: otherwise documents the requester may
    not read would push readable ones out and change the answer. The owner role has no row-level
    security, so only the SQL filter is under test."""
    add_departments(owner_session)
    secret = "".join(f"## Mục {n}\n\nvpn\n\n" for n in range(SEARCH_DEPTH + 5))
    write_doc(
        tmp_path,
        "CS-001",
        f"# Lương\n\n{secret}",
        visibility="restricted",
        audience="[{department: NS}]",
    )
    write_doc(tmp_path, "KB-001", "# Máy in\n\nCài máy in.\n", visibility="public")
    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)
    embedder = FakeEmbedder(["vpn"])
    embed_chunks(owner_session, embedder)
    owner_session.commit()

    result = runner(owner_session)(ANONYMOUS, "vpn", models=RetrievalModels(embedder))

    assert refs(result) == ["KB-001#1"]
    assert result.hits[0].dense is not None
