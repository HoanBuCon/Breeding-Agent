"""The doc_qa subgraph with the hybrid pipeline: what it retrieves and what it records."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from company_rows import run_context
from knowledge_corpus import add_departments, write_doc
from retrieval_fakes import FakeEmbedder, fake_models
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from helpdesk.agent.doc_qa import DocQa
from helpdesk.agent.llm.fake import FakeProvider, text_reply
from helpdesk.agent.tools.documents import ConsultDocumentsArgs, build_consult_documents_tool
from helpdesk.agent.tools.registry import ToolEnv
from helpdesk.core.clock import FrozenClock
from helpdesk.core.config import Settings
from helpdesk.core.retrieval import RetrievalModels
from helpdesk.core.rng import SeededRng
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.knowledge.ingest import embed_chunks, ingest_knowledge

pytestmark = pytest.mark.db

ANONYMOUS = ActionContext(channel="agent", conversation_id=1)
SECRET = "SECRETMARK bốn tháng lương"
REPLY = text_reply(
    json.dumps(
        {
            "status": "answered",
            "answer": "Đặt lại ở cổng [KB-001#1].",
            "citations": ["KB-001#1"],
            "missing": [],
        },
        ensure_ascii=False,
    )
)


@pytest.fixture
def indexed(owner_session: Session, tmp_path: Path, frozen_clock: FrozenClock):
    add_departments(owner_session)
    write_doc(
        tmp_path,
        "KB-001",
        "# Mật khẩu\n\n## Quên mật khẩu\n\nVào cổng tự phục vụ để đặt lại mật khẩu.\n",
        visibility="public",
    )
    write_doc(
        tmp_path,
        "CS-001",
        f"# Lương\n\n{SECRET} mật khẩu mật khẩu\n",
        visibility="restricted",
        audience="[{department: NS}]",
    )
    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)
    models, embedder, reranker = fake_models()
    embed_chunks(owner_session, embedder)
    owner_session.commit()
    return models, embedder, reranker


def build_qa(
    settings: Settings, engine: Engine, clock, rng, models: RetrievalModels, mode: str, **changes
) -> DocQa:
    rc = run_context(settings, engine, clock, rng)
    rc = replace(
        rc,
        settings=rc.settings.model_copy(update={"retrieval_mode": mode}),
        retrieval_models=models,
        **changes,
    )
    return DocQa(FakeProvider([REPLY]), rc)


@pytest.fixture
def qa_for(
    settings: Settings, app_engine: Engine, frozen_clock: FrozenClock, seeded_rng: SeededRng
):
    return lambda models, mode, **changes: build_qa(
        settings, app_engine, frozen_clock, seeded_rng, models, mode, **changes
    )


def test_the_answer_records_the_mode_that_ran_and_every_stage_score(qa_for, indexed) -> None:
    models, _, _ = indexed

    answer = qa_for(models, "hybrid_rerank").answer(ANONYMOUS, "quên mật khẩu", "troubleshooting")

    assert answer.retrieval_mode == "hybrid_rerank"
    assert set(answer.stage_scores["KB-001#1"]) == {"bm25", "dense", "rrf", "rerank"}
    assert answer.scores["KB-001#1"] == answer.stage_scores["KB-001#1"]["rerank"]


def test_the_trace_not_the_model_view_carries_mode_and_stage_scores_without_passage_text(
    qa_for, indexed, session: Session, frozen_clock: FrozenClock, seeded_rng: SeededRng, settings
) -> None:
    models, _, _ = indexed
    tool = build_consult_documents_tool(qa_for(models, "hybrid_rerank"))
    env = ToolEnv(
        session, ANONYMOUS, PolicyEngine(frozen_clock), frozen_clock, seeded_rng, settings
    )

    outcome = tool.handler(
        env, ConsultDocumentsArgs(question="quên mật khẩu", purpose="troubleshooting")
    )

    data = outcome.data
    assert set(data) == {
        "answer_status",
        "draft_answer",
        "citations",
        "missing",
        "citation_warning",
        "retrieved",
    }
    assert data["retrieved"][0].keys() == {"ref", "score"}
    assert outcome.trace["retrieval_mode"] == "hybrid_rerank"
    stages = outcome.trace["stage_scores"]["KB-001#1"]
    assert set(stages) == {"bm25", "dense", "rrf", "rerank"}
    assert data["retrieved"][0]["score"] == pytest.approx(stages["rerank"], abs=1e-4)
    dumped = json.dumps([data, outcome.trace], ensure_ascii=False)
    assert "Vào cổng tự phục vụ để đặt lại mật khẩu." not in dumped.replace(
        data["citations"][0]["quote"], ""
    )
    assert "CS-001" not in dumped and "SECRETMARK" not in dumped


def test_a_fallback_is_recorded_as_the_mode_that_really_ran(qa_for, indexed) -> None:
    answer = qa_for(RetrievalModels(), "hybrid").answer(ANONYMOUS, "quên mật khẩu", "policy")

    assert answer.retrieval_mode == "bm25"
    assert set(answer.stage_scores["KB-001#1"]) == {"bm25"}


def test_nothing_found_still_records_the_mode(qa_for, indexed) -> None:
    models, _, _ = indexed

    answer = qa_for(models, "hybrid").answer(ANONYMOUS, "?!", "policy")

    assert answer.status == "not_found"
    assert answer.retrieval_mode == "hybrid"


def test_the_passages_the_model_writes_from_never_include_a_forbidden_document(
    qa_for, indexed
) -> None:
    models, _, _ = indexed
    qa = qa_for(models, "hybrid_rerank")

    qa.answer(ANONYMOUS, "mật khẩu lương", "policy")

    sent = json.dumps(
        [m.content for m in qa._providers.generate.calls[0].messages],  # type: ignore[attr-defined]
        ensure_ascii=False,
    )
    assert "SECRETMARK" not in sent


def test_the_query_is_embedded_before_a_database_session_is_opened(
    settings: Settings,
    app_engine: Engine,
    frozen_clock: FrozenClock,
    seeded_rng: SeededRng,
    indexed,
) -> None:
    models, _, reranker = indexed
    events: list[str] = []

    class Recording(FakeEmbedder):
        def embed_query(self, text: str) -> list[float]:
            events.append("embed")
            return super().embed_query(text)

    recording = Recording(["vpn", "luong", "mat khau"])
    rc = run_context(settings, app_engine, frozen_clock, seeded_rng)
    real_factory = rc.session_factory

    def watched_factory():
        events.append("session")
        return real_factory()

    rc = replace(
        rc,
        settings=rc.settings.model_copy(update={"retrieval_mode": "hybrid"}),
        retrieval_models=RetrievalModels(recording, reranker),
        session_factory=watched_factory,  # type: ignore[arg-type]
    )
    # Only the vectors' name matters to the search, so give the stored ones the same name
    recording.name = models.embedder.name  # type: ignore[union-attr]

    DocQa(FakeProvider([REPLY]), rc).answer(ANONYMOUS, "quên mật khẩu", "policy")

    assert events[:2] == ["embed", "session"]
