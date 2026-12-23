from pathlib import Path

import pytest
from eval_support import drop_database
from knowledge_corpus import add_departments, write_doc
from retrieval_fakes import fake_models
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from helpdesk import cli
from helpdesk.cli import app
from helpdesk.core import db_admin
from helpdesk.core.config import Settings
from helpdesk.core.db import make_engine
from helpdesk.core.retrieval import RetrievalModels
from helpdesk.models import schema
from helpdesk.models.documents import Document, DocumentChunk
from helpdesk_eval.common.database import run_database

pytestmark = pytest.mark.db

REPO_KNOWLEDGE = Path(__file__).resolve().parents[4] / "knowledge"
UNEMBEDDED = text(
    "SELECT count(*) FROM document_chunks WHERE embedding_model IS DISTINCT FROM :name"
)
ALL_CHUNKS = text("SELECT count(*) FROM document_chunks")
RESET_DATABASE = "helpdesk_test_knowledge_cli"


def document_count(session: Session) -> int:
    session.expire_all()
    return session.scalar(select(func.count()).select_from(Document)) or 0


def test_ingest_docs_loads_the_directory_and_a_second_run_changes_nothing(
    owner_session: Session,
    test_database: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    add_departments(owner_session)
    owner_session.commit()
    write_doc(tmp_path, "KB-001")
    write_doc(tmp_path, "KB-002")
    monkeypatch.setenv("KNOWLEDGE_DIR", str(tmp_path))
    monkeypatch.setenv("DB_NAME", test_database)
    runner = CliRunner()

    first = runner.invoke(app, ["ingest-docs", "--database", test_database])
    second = runner.invoke(app, ["ingest-docs", "--database", test_database])

    assert first.exit_code == 0, first.output
    assert "2 created" in first.output
    assert "2 unchanged" in second.output
    assert document_count(owner_session) == 2


def test_ingest_docs_reports_a_bad_file_and_exits_with_an_error(
    owner_session: Session,
    test_database: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "broken.md").write_text("no front matter", encoding="utf-8")
    monkeypatch.setenv("KNOWLEDGE_DIR", str(tmp_path))

    result = CliRunner().invoke(app, ["ingest-docs", "--database", test_database])

    assert result.exit_code == 2
    assert "broken.md" in result.output
    assert document_count(owner_session) == 0


def test_ingest_docs_refuses_a_database_that_is_not_managed() -> None:
    result = CliRunner().invoke(app, ["ingest-docs", "--database", "postgres"])

    assert result.exit_code == 2


@pytest.fixture
def reset_database(settings: Settings, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("KNOWLEDGE_DIR", str(REPO_KNOWLEDGE))
    yield RESET_DATABASE
    with db_admin.connect(settings, "admin", "postgres") as connection:
        connection.execute(f'DROP DATABASE IF EXISTS "{RESET_DATABASE}" WITH (FORCE)')


@pytest.mark.skipif(
    not REPO_KNOWLEDGE.is_dir() or not any(REPO_KNOWLEDGE.rglob("*.md")),
    reason="knowledge/ has no documents",
)
def test_reset_db_loads_the_real_knowledge_store_unless_empty(
    settings: Settings, reset_database: str
) -> None:
    from helpdesk.core.db import make_engine

    runner = CliRunner()
    full = runner.invoke(app, ["reset-db", "--database", reset_database, "--yes"])
    assert full.exit_code == 0, full.output
    assert "documents:" in full.output
    engine = make_engine(settings, role="owner", database=reset_database)
    try:
        with Session(engine) as session:
            loaded = document_count(session)
        assert loaded >= 1

        empty = runner.invoke(app, ["reset-db", "--database", reset_database, "--yes", "--empty"])
        assert empty.exit_code == 0, empty.output
        with Session(engine) as session:
            assert document_count(session) == 0
    finally:
        engine.dispose()


def test_ingest_docs_embeds_the_chunks_when_an_embedder_is_loaded_and_only_once(
    owner_session: Session,
    test_database: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    add_departments(owner_session)
    owner_session.commit()
    write_doc(tmp_path, "KB-001", "# A\n\n## B\n\nx\n\n## C\n\ny\n")
    monkeypatch.setenv("KNOWLEDGE_DIR", str(tmp_path))
    monkeypatch.setenv("DB_NAME", test_database)
    models, embedder, _ = fake_models()
    monkeypatch.setattr(cli, "load_retrieval_models", lambda settings: models)
    runner = CliRunner()

    first = runner.invoke(cli.app, ["ingest-docs", "--database", test_database])
    second = runner.invoke(cli.app, ["ingest-docs", "--database", test_database])

    assert first.exit_code == 0, first.output
    assert "2 chunk(s) embedded" in first.output
    assert "0 chunk(s) embedded" in second.output
    owner_session.expire_all()
    assert (
        owner_session.scalar(
            select(func.count()).where(DocumentChunk.embedding_model == embedder.name)
        )
        == 2
    )


def test_ingest_docs_without_an_embedder_says_nothing_about_vectors(
    owner_session: Session,
    test_database: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    add_departments(owner_session)
    owner_session.commit()
    write_doc(tmp_path, "KB-001")
    monkeypatch.setenv("KNOWLEDGE_DIR", str(tmp_path))
    monkeypatch.setenv("DB_NAME", test_database)
    monkeypatch.setattr(cli, "load_retrieval_models", lambda settings: RetrievalModels())

    result = CliRunner().invoke(cli.app, ["ingest-docs", "--database", test_database])

    assert result.exit_code == 0, result.output
    assert "embedded" not in result.output


def test_a_template_built_with_an_embedder_already_holds_the_vectors(
    settings: Settings,
    test_database: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    name = f"{test_database}_hook_seed"
    write_doc(tmp_path, "KB-001", "# A\n\n## B\n\nx\n\n## C\n\ny\n", visibility="public")
    models, embedder, _ = fake_models()
    monkeypatch.setattr(cli, "load_retrieval_models", lambda settings: models)
    custom = settings.model_copy(update={"knowledge_dir": tmp_path})

    schema.create_template(custom, name, populate=cli._populate_hook(custom, name, empty=False))
    try:
        # A template accepts no connections: look at a clone, as an evaluation run does
        with run_database(settings, name) as clone:
            engine = make_engine(settings, role="owner", database=clone.name)
            try:
                with engine.connect() as connection:
                    unembedded = connection.execute(
                        UNEMBEDDED, {"name": embedder.name}
                    ).scalar_one()
                    total = connection.execute(ALL_CHUNKS).scalar_one()
            finally:
                engine.dispose()
    finally:
        drop_database(settings, name)

    assert (total, unembedded) == (2, 0)
