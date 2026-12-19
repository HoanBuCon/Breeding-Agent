"""A scenario run must not silently use another retrieval mode than the one configured."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from eval_support import Playbook, dev_scenario, drop_database, make_runner, request_for
from intake_support import intake_request, make_intake_runner, vpn_sample
from knowledge_corpus import write_doc
from retrieval_fakes import fake_models
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from helpdesk.agent.checkpoint import setup_checkpoint_tables
from helpdesk.agent.llm.fake import text_reply
from helpdesk.core.clock import SystemClock
from helpdesk.core.config import Settings
from helpdesk.core.retrieval import Embedder, RetrievalModels
from helpdesk.models import schema
from helpdesk.models.documents import DocumentChunk
from helpdesk.seed import populate
from helpdesk.services.knowledge.ingest import embed_chunks, ingest_knowledge
from helpdesk_eval.agent_configs import AGENT_CONFIGS
from helpdesk_eval.database import require_vectors
from helpdesk_eval.intake_report import markdown_intake_report
from helpdesk_eval.report import markdown_report
from helpdesk_eval.simulator import Say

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
            ingest_knowledge(session, knowledge, clock=SystemClock())
            if embedder:
                embed_chunks(session, embedder)
        setup_checkpoint_tables(settings, name)

    schema.create_template(settings, name, populate=hook)


@pytest.fixture
def template_name(test_database: str) -> str:
    """Derived from the test database name, so parallel pytest runs never share a template."""
    return f"{test_database}_models_seed"


@pytest.fixture
def knowledge(tmp_path: Path) -> Path:
    write_doc(tmp_path, "KB-001", "# Mật khẩu\n\nĐặt lại mật khẩu.\n", visibility="public")
    return tmp_path


@pytest.fixture
def template_with_documents(
    settings: Settings, template_name: str, knowledge: Path
) -> Iterator[str]:
    """A bm25 setup: documents, no vectors."""
    build_documents_template(settings, template_name, knowledge, None)
    yield template_name
    drop_database(settings, template_name)


@pytest.fixture
def template_with_vectors(settings: Settings, template_name: str, knowledge: Path) -> Iterator[str]:
    build_documents_template(settings, template_name, knowledge, FAKE_MODELS[1])
    yield template_name
    drop_database(settings, template_name)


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


def intake_playbook() -> Playbook:
    return Playbook(agent=lambda: [text_reply("x")], user=[])


def test_an_intake_runner_for_a_model_mode_refuses_to_start_without_the_models(
    settings: Settings,
) -> None:
    with pytest.raises(ValueError, match="embedder"):
        make_intake_runner(settings, intake_playbook(), "unused", retrieval_mode="hybrid")


def test_a_template_without_vectors_stops_an_intake_run_with_the_reason(
    settings: Settings, template_with_documents: str
) -> None:
    runner = make_intake_runner(
        settings,
        intake_playbook(),
        template_with_documents,
        retrieval_models=FAKE_MODELS[0],
        retrieval_mode="hybrid",
    )

    record = runner.run(intake_request(vpn_sample()))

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


def test_both_runners_hand_the_models_to_the_run_context(
    settings: Settings, template_with_vectors: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from helpdesk_eval import intake_runner, runner

    models = FAKE_MODELS[0]
    seen: list[RetrievalModels | None] = []
    for module in (runner, intake_runner):
        real = module.build_run_context

        def spy(*args, _real=real, **kwargs):
            seen.append(kwargs.get("retrieval_models"))
            return _real(*args, **kwargs)

        monkeypatch.setattr(module, "build_run_context", spy)

    make_runner(
        settings,
        Playbook(agent=lambda: [text_reply("x")], user=[Say("x")]),
        template_with_vectors,
        retrieval_models=models,
        retrieval_mode="hybrid",
    ).run(request_for(dev_scenario("SV02-a-01"), A1))
    make_intake_runner(
        settings,
        intake_playbook(),
        template_with_vectors,
        retrieval_models=models,
        retrieval_mode="hybrid",
    ).run(intake_request(vpn_sample()))

    assert seen == [models, models]
