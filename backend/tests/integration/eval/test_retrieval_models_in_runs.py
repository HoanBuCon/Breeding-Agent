"""A scenario run must not silently use another retrieval mode than the one configured."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from eval_support import Playbook, dev_scenario, drop_database, make_runner, request_for
from knowledge_corpus import write_doc
from retrieval_fakes import fake_models
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from helpdesk.agent.checkpoint import setup_checkpoint_tables
from helpdesk.agent.llm.fake import text_reply
from helpdesk.core.clock import SystemClock
from helpdesk.core.config import Settings
from helpdesk.core.retrieval import RetrievalModels
from helpdesk.models import schema
from helpdesk.models.documents import DocumentChunk
from helpdesk.seed import populate
from helpdesk.services.knowledge.ingest import embed_chunks, ingest_knowledge
from helpdesk_eval.agent_configs import AGENT_CONFIGS
from helpdesk_eval.database import require_vectors
from helpdesk_eval.simulator import Say

pytestmark = pytest.mark.db

A1 = AGENT_CONFIGS["A1"]
TEMPLATE_WITH_DOCUMENTS = "helpdesk_test_rag_models_seed"


@pytest.fixture
def template_with_documents(
    settings: Settings, test_database: str, tmp_path: Path
) -> Iterator[str]:
    """What ``helpdesk-admin create-template`` builds with bm25 set: documents, no vectors."""
    write_doc(tmp_path, "KB-001", "# Mật khẩu\n\nĐặt lại mật khẩu.\n", visibility="public")

    def hook(engine: Engine) -> None:
        secret = settings.app_secret_key.get_secret_value()
        populate(engine, clock=SystemClock(), secret=secret)
        with Session(engine) as session, session.begin():
            ingest_knowledge(session, tmp_path, clock=SystemClock())
        setup_checkpoint_tables(settings, TEMPLATE_WITH_DOCUMENTS)

    schema.create_template(settings, TEMPLATE_WITH_DOCUMENTS, populate=hook)
    yield TEMPLATE_WITH_DOCUMENTS
    drop_database(settings, TEMPLATE_WITH_DOCUMENTS)


def test_a_runner_for_a_model_mode_refuses_to_start_without_the_models(settings: Settings) -> None:
    playbook = Playbook(agent=lambda: [text_reply("x")], user=[Say("x")])

    with pytest.raises(ValueError, match="embedder and reranker"):
        make_runner(settings, playbook, retrieval_mode="hybrid_rerank")


def test_a_template_without_vectors_stops_a_hybrid_run_with_the_reason(
    settings: Settings, template_with_documents: str
) -> None:
    models, _, _ = fake_models()
    playbook = Playbook(agent=lambda: [text_reply("x")], user=[Say("x")])
    runner = make_runner(
        settings,
        playbook,
        template_with_documents,
        retrieval_models=models,
        retrieval_mode="hybrid",
    )

    record = runner.run(request_for(dev_scenario("SV02-a-01"), A1))

    assert record.status == "infra_error"
    assert "have no vector" in (record.detail or "")


def test_require_vectors_accepts_complete_vectors_and_the_bm25_mode(
    owner_session: Session, owner_engine: Engine, tmp_path: Path
) -> None:
    write_doc(tmp_path, "KB-001", "# A\n\nx\n", visibility="public")
    ingest_knowledge(owner_session, tmp_path, clock=SystemClock())
    models, embedder, _ = fake_models()
    owner_session.commit()

    require_vectors(owner_engine, "bm25", models)
    with pytest.raises(ValueError, match="1 document chunk"):
        require_vectors(owner_engine, "hybrid", models)
    embed_chunks(owner_session, embedder)
    owner_session.commit()
    require_vectors(owner_engine, "hybrid", models)
    owner_session.query(DocumentChunk).update({"embedding_model": "old"})
    owner_session.commit()
    with pytest.raises(ValueError, match="no vector from"):
        require_vectors(owner_engine, "hybrid", models)


def test_require_vectors_has_nothing_to_check_without_an_embedder(owner_engine: Engine) -> None:
    require_vectors(owner_engine, "hybrid", RetrievalModels())
