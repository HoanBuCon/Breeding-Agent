"""Hybrid retrieval with fake models: permissions at every stage, fusion, depth, fallback."""

import logging
from collections.abc import Callable
from itertools import pairwise
from pathlib import Path

import pytest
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

ANONYMOUS = ActionContext(channel="agent", conversation_id=1)
ACCOUNTANT = ActionContext(
    channel="agent",
    conversation_id=1,
    identity_level="authenticated",
    authenticated_employee_id=1,
    department_code="KT",
    role="employee",
)
HR_STAFF = ActionContext(
    channel="agent",
    conversation_id=1,
    identity_level="authenticated",
    authenticated_employee_id=2,
    department_code="NS",
    role="hr",
)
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
@pytest.mark.parametrize("mode", ["hybrid", "hybrid_rerank"])
def test_a_forbidden_document_that_is_the_nearest_vector_never_appears_nor_reaches_the_reranker(
    layer: str, mode: str, session: Session, owner_session: Session, models, knowledge
) -> None:
    retrieval, _, reranker = models
    # The owner role is not subject to row-level security: only the SQL filter protects there
    run = runner(session if layer.startswith("sql filter and") else owner_session)

    result = run(ACCOUNTANT, "vpn", mode=mode, models=retrieval, top_k=10)

    assert result.mode == mode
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


def test_the_query_vector_uses_the_query_and_the_passages_use_the_stored_vectors(
    run: Run, models
) -> None:
    retrieval, embedder, _ = models

    run(ACCOUNTANT, "mật khẩu", models=retrieval)

    assert embedder.query_calls == ["mật khẩu"]


def test_a_query_vector_computed_beforehand_is_used_instead_of_embedding_again(
    run: Run, models
) -> None:
    retrieval, embedder, _ = models
    vector = search_module.embed_query("hybrid", "vpn", retrieval)

    run(ACCOUNTANT, "vpn", models=retrieval, query_vector=vector)

    assert embedder.query_calls == ["vpn"]


def test_a_hit_carries_the_value_of_every_stage_that_ran(run: Run, models) -> None:
    retrieval, _, _ = models

    hybrid = run(ACCOUNTANT, "mật khẩu", mode="hybrid", models=retrieval).hits[0]
    reranked = run(ACCOUNTANT, "mật khẩu", mode="hybrid_rerank", models=retrieval).hits[0]
    keyword = run(ACCOUNTANT, "mật khẩu", mode="bm25").hits[0]

    assert (hybrid.bm25, hybrid.dense, hybrid.rrf) != (None, None, None)
    assert hybrid.rerank is None and hybrid.score == hybrid.rrf
    assert reranked.rerank is not None and reranked.score == reranked.rerank
    assert (keyword.bm25, keyword.dense, keyword.rrf, keyword.rerank) == (
        keyword.score,
        None,
        None,
        None,
    )


def test_the_fused_score_is_the_reciprocal_rank_sum_of_the_two_rankings(run: Run, models) -> None:
    retrieval, _, _ = models

    hits = run(ACCOUNTANT, "mật khẩu", models=retrieval).hits

    top = hits[0]
    assert top.ref == "KB-001#1"
    assert top.rrf == pytest.approx(1 / 61 + 1 / 61)
    assert all((a.rrf or 0) >= (b.rrf or 0) for a, b in pairwise(hits))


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


def test_the_reranker_reads_the_title_heading_and_text_of_each_candidate(run: Run, models) -> None:
    retrieval, _, reranker = models

    run(ACCOUNTANT, "mật khẩu", mode="hybrid_rerank", models=retrieval)

    assert any(
        passage.startswith("Tài liệu KB-001 > Mật khẩu > Quên mật khẩu\nĐặt lại mật khẩu")
        for passage in reranker.received_passages
    )


def test_the_depth_constants_are_thirty_and_twenty() -> None:
    assert (SEARCH_DEPTH, FUSED_DEPTH) == (30, 20)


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


def test_the_vector_ranking_is_cut_at_the_search_depth(
    session: Session, crowded: RetrievalModels
) -> None:
    allowed = allowed_document_ids(session, ANONYMOUS)
    assert crowded.embedder is not None
    chunks = search_module._load_chunks(session, allowed)

    ranking = search_module._dense_ranking(
        session, allowed, crowded.embedder.name, crowded.embedder.embed_query("vpn"), chunks
    )

    assert len(chunks) > SEARCH_DEPTH
    assert len(ranking) == SEARCH_DEPTH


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


@pytest.mark.parametrize("mode", ["bm25", "hybrid", "hybrid_rerank"])
def test_equal_scores_are_ordered_by_document_code_and_stay_that_way(
    run: Run, tied: RetrievalModels, mode: str
) -> None:
    first = run(ANONYMOUS, "vpn", mode=mode, models=tied)
    second = run(ANONYMOUS, "vpn", mode=mode, models=tied)

    assert refs(first) == ["KB-010#1", "KB-011#1", "KB-012#1"]
    assert first == second


def test_without_an_embedder_a_hybrid_search_runs_as_bm25_and_warns_once(
    run: Run, models, caplog: pytest.LogCaptureFixture
) -> None:
    expected = run(ACCOUNTANT, "mật khẩu", mode="bm25")
    with caplog.at_level(logging.WARNING):
        first = run(ACCOUNTANT, "mật khẩu", mode="hybrid")
        second = run(ACCOUNTANT, "mật khẩu", mode="hybrid")

    assert first.mode == second.mode == "bm25"
    assert first.hits == second.hits == expected.hits
    assert [r.levelno for r in caplog.records].count(logging.WARNING) == 1
    assert "no embedding model" in caplog.text


def test_without_a_reranker_a_hybrid_rerank_search_runs_as_bm25_and_warns_once(
    run: Run, models, caplog: pytest.LogCaptureFixture
) -> None:
    _, embedder, _ = models
    embedder_only = RetrievalModels(embedder, None)
    with caplog.at_level(logging.WARNING):
        first = run(ACCOUNTANT, "mật khẩu", mode="hybrid_rerank", models=embedder_only)
        run(ACCOUNTANT, "mật khẩu", mode="hybrid_rerank", models=embedder_only)

    assert first.mode == "bm25"
    assert [r.levelno for r in caplog.records].count(logging.WARNING) == 1
    assert "no reranker" in caplog.text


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


def test_a_fallback_warning_never_names_a_document(
    run: Run, models, owner_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    retrieval, _, _ = models
    owner_session.execute(update(DocumentChunk).values(embedding=None))
    owner_session.commit()

    with caplog.at_level(logging.WARNING):
        run(HR_STAFF, "mật khẩu", models=retrieval)
        run(ACCOUNTANT, "mật khẩu", models=RetrievalModels())

    assert caplog.records
    for record in caplog.records:
        assert "CS-001" not in record.getMessage() and "KB-" not in record.getMessage()


def test_an_empty_query_or_scope_finds_nothing_in_any_mode(session: Session, models) -> None:
    retrieval, _, _ = models

    assert search(
        session,
        ANONYMOUS,
        "?!",
        allowed_ids=frozenset({1}),
        top_k=3,
        mode="hybrid",
        models=retrieval,
    ) == SearchResult([], "hybrid")
    assert search(
        session, ANONYMOUS, "vpn", allowed_ids=frozenset(), top_k=3, mode="hybrid", models=retrieval
    ) == SearchResult([], "hybrid")


@pytest.mark.parametrize("mode", ["hybrid", "hybrid_rerank"])
def test_hybrid_modes_leave_every_persona_inside_its_scope(
    session: Session, owner_session: Session, models, mode: str
) -> None:
    retrieval, _, _ = models
    for ctx in (ANONYMOUS, ACCOUNTANT, HR_STAFF):
        allowed = allowed_document_ids(owner_session, ctx)
        result = search(
            session,
            ctx,
            "mật khẩu vpn lương",
            allowed_ids=allowed,
            top_k=50,
            mode=mode,  # type: ignore[arg-type]
            models=retrieval,
        )
        readable = {
            code for (code,) in owner_session.query(Document.code).filter(Document.id.in_(allowed))
        }
        assert {hit.document_code for hit in result.hits} <= readable


def test_a_vector_row_of_a_chunk_replaced_after_the_chunks_were_loaded_is_skipped(
    session: Session, models
) -> None:
    embedder = models[1]
    allowed = allowed_document_ids(session, ACCOUNTANT)
    chunks = search_module._load_chunks(session, allowed)
    subset = chunks[1:]  # as if the first chunk was re-ingested under a new id in between

    ranking = search_module._dense_ranking(
        session, allowed, embedder.name, embedder.embed_query("mật khẩu"), subset
    )

    assert len(ranking) == len(subset)
    assert all(0 <= index < len(subset) for index, _ in ranking)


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
