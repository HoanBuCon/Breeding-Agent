import logging
from collections.abc import Callable
from pathlib import Path

import pytest
from knowledge_corpus import add_departments, write_doc
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.clock import FrozenClock
from helpdesk.models.documents import Document
from helpdesk.policy.context import ActionContext
from helpdesk.services.knowledge import search as search_module
from helpdesk.services.knowledge.acl import allowed_document_ids
from helpdesk.services.knowledge.ingest import ingest_knowledge
from helpdesk.services.knowledge.search import SearchHit, search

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
SALARY_BODY = (
    "# Quy chế lương\n\n## Thang bảng lương\n\nBảng lương thưởng cuối năm của nhân viên.\n"
)


@pytest.fixture
def knowledge_dir(owner_session: Session, tmp_path: Path, frozen_clock: FrozenClock) -> Path:
    add_departments(owner_session)
    write_doc(
        tmp_path,
        "KB-001",
        "# Mật khẩu\n\n## Quên mật khẩu\n\nVào cổng tự phục vụ để đặt lại mật khẩu.\n\n"
        "## Khóa tài khoản\n\nTài khoản bị khóa sau 5 lần nhập sai.\n",
        visibility="public",
    )
    write_doc(
        tmp_path, "KB-002", "# VPN\n\nCài VPN bằng ứng dụng của công ty.\n", visibility="internal"
    )
    write_doc(
        tmp_path, "CS-001", SALARY_BODY, visibility="restricted", audience="[{department: NS}]"
    )
    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)
    owner_session.commit()
    return tmp_path


Run = Callable[..., list[SearchHit]]


@pytest.fixture
def run(session: Session, knowledge_dir: Path) -> Run:
    def run(ctx: ActionContext, query: str, **kwargs) -> list[SearchHit]:
        allowed = allowed_document_ids(session, ctx)
        options = {"top_k": 5, "mode": "bm25", **kwargs}
        return search(session, ctx, query, allowed_ids=allowed, **options).hits

    return run


def test_a_hit_carries_the_reference_title_heading_text_and_score(run: Run) -> None:
    hits = run(ANONYMOUS, "quên mật khẩu")

    top = hits[0]
    assert top.ref == "KB-001#1"
    assert (top.title, top.heading) == ("Tài liệu KB-001", "Mật khẩu > Quên mật khẩu")
    assert "đặt lại mật khẩu" in top.text
    assert top.score > 0


def test_search_ignores_case_and_diacritics_of_the_query(run: Run) -> None:
    assert [h.ref for h in run(ANONYMOUS, "QUEN MAT KHAU")] == [
        h.ref for h in run(ANONYMOUS, "quên mật khẩu")
    ]


def test_the_result_names_the_mode_that_really_ran(session: Session, knowledge_dir: Path) -> None:
    allowed = allowed_document_ids(session, ANONYMOUS)
    for requested in ("bm25", "hybrid", "hybrid_rerank"):
        result = search(
            session,
            ANONYMOUS,
            "mật khẩu",
            allowed_ids=allowed,
            top_k=3,
            mode=requested,  # type: ignore[arg-type]
        )
        assert result.mode == "bm25"


def test_top_k_limits_the_number_of_hits(run: Run) -> None:
    assert len(run(ACCOUNTANT, "mật khẩu vpn tài khoản", top_k=2)) == 2


def test_hits_are_ordered_by_score_and_repeatable(run: Run) -> None:
    first = run(ACCOUNTANT, "mật khẩu tài khoản vpn")
    assert [h.score for h in first] == sorted((h.score for h in first), reverse=True)
    assert first == run(ACCOUNTANT, "mật khẩu tài khoản vpn")


def test_a_query_without_words_or_matches_finds_nothing(run: Run) -> None:
    assert run(ANONYMOUS, "?!") == []
    assert run(ANONYMOUS, "kubernetes") == []


def test_a_restricted_document_is_found_only_by_its_audience(run: Run) -> None:
    assert run(HR_STAFF, "lương thưởng")[0].ref == "CS-001#1"
    assert run(ACCOUNTANT, "lương thưởng") == []
    assert run(ANONYMOUS, "lương thưởng") == []


def test_ids_outside_the_scope_are_blocked_by_rls_even_if_the_caller_passes_them(
    session: Session, knowledge_dir: Path, owner_session: Session
) -> None:
    everything = allowed_document_ids(owner_session, HR_STAFF)
    result = search(
        session, ACCOUNTANT, "lương thưởng", allowed_ids=everything, top_k=5, mode="bm25"
    )
    assert result.hits == []


def test_no_allowed_documents_means_no_hits(session: Session, knowledge_dir: Path) -> None:
    result = search(session, HR_STAFF, "mật khẩu", allowed_ids=frozenset(), top_k=5, mode="bm25")
    assert result.hits == []


def test_allowed_ids_cannot_be_left_out() -> None:
    with pytest.raises(TypeError):
        search(None, ANONYMOUS, "x", top_k=1, mode="bm25")  # type: ignore[call-arg]


def test_scores_do_not_change_when_a_forbidden_document_is_added(
    session: Session,
    owner_session: Session,
    knowledge_dir: Path,
    run: Run,
    frozen_clock: FrozenClock,
) -> None:
    query = "mật khẩu tài khoản lương"
    before = [(h.ref, h.score) for h in run(ACCOUNTANT, query)]
    write_doc(
        knowledge_dir,
        "CS-009",
        "# Lương\n\n" + "Mật khẩu tài khoản lương lương lương. " * 30,
        visibility="restricted",
        audience="[{department: NS}]",
    )
    ingest_knowledge(owner_session, knowledge_dir, clock=frozen_clock)
    owner_session.commit()

    after = [(h.ref, h.score) for h in run(ACCOUNTANT, query)]

    assert after == before


def test_retrieval_never_leaves_the_scope_for_any_persona(
    session: Session, knowledge_dir: Path, owner_session: Session
) -> None:
    for ctx in (ANONYMOUS, ACCOUNTANT, HR_STAFF):
        allowed = allowed_document_ids(owner_session, ctx)
        hits = search(
            session,
            ctx,
            "mật khẩu vpn lương thưởng tài khoản",
            allowed_ids=allowed,
            top_k=50,
            mode="bm25",
        ).hits
        permitted = set(
            owner_session.scalars(select(Document.code).where(Document.id.in_(allowed)))
        )
        assert {h.document_code for h in hits} <= permitted


@pytest.mark.parametrize("mode", ["hybrid", "hybrid_rerank"])
def test_a_mode_without_its_models_falls_back_to_bm25_and_warns_once(
    run: Run, caplog: pytest.LogCaptureFixture, mode: str
) -> None:
    search_module.warn_fallback.cache_clear()
    expected = run(ANONYMOUS, "quên mật khẩu")
    with caplog.at_level(logging.WARNING):
        first = run(ANONYMOUS, "quên mật khẩu", mode=mode)
        second = run(ANONYMOUS, "quên mật khẩu", mode=mode)

    assert first == second == expected
    reasons = 1 if mode == "hybrid" else 2  # hybrid_rerank lacks the embedder and the reranker
    assert [r.levelno for r in caplog.records].count(logging.WARNING) == reasons
    assert "falls back to bm25" in caplog.text
