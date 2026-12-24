"""A scenario run must not silently use another retrieval mode than the one configured."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from eval_support import Playbook, dev_scenario, drop_database, make_runner, request_for
from ingest_support import ingest
from intake_support import intake_request, make_intake_runner, vpn_sample
from knowledge_corpus import write_doc
from retrieval_fakes import FakeEmbedder, fake_models
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from agent67.checkpoint import setup_checkpoint_tables
from agent67.knowledge.ingest import embed_chunks
from agent67.llm.fake import text_reply
from agent67.models.documents import DocumentChunk
from helpdesk.assembly import TABLES
from helpdesk.core.clock import SystemClock
from helpdesk.core.config import Settings
from helpdesk.core.retrieval import Embedder, RetrievalModels
from helpdesk.models import schema
from helpdesk.seed import populate
from helpdesk_eval.common.agent_configs import AGENT_CONFIGS
from helpdesk_eval.common.database import require_vectors
from helpdesk_eval.common.simulator import Say
from helpdesk_eval.intake.report import markdown_intake_report
from helpdesk_eval.scenarios.report import markdown_report

pytestmark = pytest.mark.db

A1 = AGENT_CONFIGS["A1"]
FAKE_MODELS = fake_models()


def build_documents_template(
    settings: Settings, name: str, knowledge: Path, embedder: Embedder | None
) -> None:
    """What ``helpdesk-admin create-template`` builds: documents, and vectors if there is an
    embedder."""

    def hook(engine: Engine) -> None:
        populate(engine, clock=SystemClock(), secret=settings.app_secret_key.get_secret_value())
        with Session(engine) as session, session.begin():
            ingest(session, knowledge, clock=SystemClock())
            if embedder:
                embed_chunks(session, embedder)
        setup_checkpoint_tables(settings, name)

    schema.create_template(settings, name, TABLES, populate=hook)


@pytest.fixture(scope="module")
def template_with_vectors(
    settings: Settings, test_database: str, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[str]:
    """One documents template for the module: building one costs a full seed."""
    name = f"{test_database}_models_seed"
    knowledge = tmp_path_factory.mktemp("knowledge")
    write_doc(knowledge, "KB-001", "# Mật khẩu\n\nĐặt lại mật khẩu.\n", visibility="public")
    build_documents_template(settings, name, knowledge, FAKE_MODELS[1])
    yield name
    drop_database(settings, name)


def intake_playbook() -> Playbook:
    return Playbook(agent=lambda: [text_reply("x")], user=[])


def scenario_playbook() -> Playbook:
    return Playbook(agent=lambda: [text_reply("x")], user=[Say("x")])


def test_a_runner_for_a_model_mode_refuses_to_start_without_the_models(
    settings: Settings,
) -> None:
    with pytest.raises(ValueError, match="embedder and reranker"):
        make_runner(settings, scenario_playbook(), retrieval_mode="hybrid_rerank")
    with pytest.raises(ValueError, match="embedder"):
        make_intake_runner(settings, intake_playbook(), "unused", retrieval_mode="hybrid")


def test_require_vectors_accepts_only_complete_vectors_of_the_loaded_embedder(
    owner_session: Session, owner_engine: Engine, tmp_path: Path
) -> None:
    write_doc(tmp_path, "KB-001", "# A\n\nx\n", visibility="public")
    ingest(owner_session, tmp_path, clock=SystemClock())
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


def test_vectors_of_another_embedder_stop_both_runs_with_the_reason(
    settings: Settings, template_with_vectors: str
) -> None:
    other = RetrievalModels(FakeEmbedder(["vpn"], name="other-embedder/1"))
    scenario_runner = make_runner(
        settings,
        scenario_playbook(),
        template_with_vectors,
        retrieval_models=other,
        retrieval_mode="hybrid",
    )
    intake_runner = make_intake_runner(
        settings,
        intake_playbook(),
        template_with_vectors,
        retrieval_models=other,
        retrieval_mode="hybrid",
    )

    records = [
        scenario_runner.run(request_for(dev_scenario("SV02-a-01"), A1)),
        intake_runner.run(intake_request(vpn_sample())),
    ]

    for record in records:
        assert record.status == "infra_error"
        assert "have no vector" in (record.detail or "")


def test_runs_on_a_template_with_vectors_record_the_retrieval_they_used(
    settings: Settings, template_with_vectors: str
) -> None:
    models, embedder, reranker = FAKE_MODELS
    scenario_runner = make_runner(
        settings,
        Playbook(agent=lambda: [text_reply("x")], user=[Say("x")]),
        template_with_vectors,
        retrieval_models=models,
        retrieval_mode="hybrid_rerank",
    )
    intake_runner = make_intake_runner(
        settings,
        intake_playbook(),
        template_with_vectors,
        retrieval_models=models,
        retrieval_mode="hybrid",
    )

    scenario_record = scenario_runner.run(request_for(dev_scenario("SV02-a-01"), A1))
    intake_record = intake_runner.run(intake_request(vpn_sample()))
    scenario, intake = scenario_record.metadata, intake_record.metadata

    assert (scenario.retrieval_mode, scenario.embedder, scenario.reranker) == (
        "hybrid_rerank",
        embedder.name,
        reranker.name,
    )
    assert (intake.retrieval_mode, intake.embedder, intake.reranker) == (
        "hybrid",
        embedder.name,
        None,
    )
    assert f"Retrieval: hybrid_rerank (embedder {embedder.name}, reranker {reranker.name})." in (
        markdown_report([scenario_record])
    )
    assert f"Retrieval: hybrid (embedder {embedder.name}, reranker none)." in (
        markdown_intake_report([intake_record])
    )
