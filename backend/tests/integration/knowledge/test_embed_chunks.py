"""Vectors are computed at ingest, only where missing, and the title is part of the text."""

from pathlib import Path

import pytest
from knowledge_corpus import add_departments, write_doc
from retrieval_fakes import FakeEmbedder
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.clock import FrozenClock
from helpdesk.core.errors import DomainError
from helpdesk.models.documents import Document, DocumentChunk
from helpdesk.services.knowledge import ingest
from helpdesk.services.knowledge.ingest import CHUNKS_PER_EMBED_CALL, embed_chunks, ingest_knowledge
from helpdesk.services.knowledge.normalize import normalize

pytestmark = pytest.mark.db

BODY = "# Mật khẩu\n\n## Quên mật khẩu\n\nĐặt lại ở cổng.\n\n## Khóa\n\nBị khóa sau 5 lần.\n"


@pytest.fixture
def knowledge(owner_session: Session, tmp_path: Path, frozen_clock: FrozenClock) -> Path:
    add_departments(owner_session)
    write_doc(tmp_path, "KB-001", BODY, visibility="public")
    write_doc(tmp_path, "KB-002", "# VPN\n\nCài vpn.\n", visibility="public")
    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)
    owner_session.commit()
    return tmp_path


def chunks(session: Session) -> list[DocumentChunk]:
    session.expire_all()
    return list(session.scalars(select(DocumentChunk).order_by(DocumentChunk.id)))


def test_every_chunk_gets_a_vector_and_the_embedder_name(
    owner_session: Session, knowledge: Path
) -> None:
    embedder = FakeEmbedder(["vpn"], name="fake/9")

    embedded = embed_chunks(owner_session, embedder)

    assert embedded == 3
    assert all(
        c.embedding is not None and c.embedding_model == "fake/9" for c in chunks(owner_session)
    )


def test_the_embedded_passage_starts_with_the_title_and_the_heading(
    owner_session: Session, knowledge: Path
) -> None:
    embedder = FakeEmbedder(["vpn"])

    embed_chunks(owner_session, embedder)

    assert "Tài liệu KB-001 > Mật khẩu > Quên mật khẩu\nĐặt lại ở cổng." in (
        embedder.embedded_passages
    )


def test_chunks_that_already_have_a_vector_of_this_embedder_are_not_embedded_again(
    owner_session: Session, knowledge: Path
) -> None:
    embedder = FakeEmbedder(["vpn"])
    embed_chunks(owner_session, embedder)
    calls_before = len(embedder.passage_calls)

    assert embed_chunks(owner_session, embedder) == 0
    assert len(embedder.passage_calls) == calls_before


def test_a_different_embedder_name_replaces_every_vector(
    owner_session: Session, knowledge: Path
) -> None:
    embed_chunks(owner_session, FakeEmbedder(["vpn"], name="model-a"))

    assert embed_chunks(owner_session, FakeEmbedder(["vpn"], name="model-b")) == 3
    assert {c.embedding_model for c in chunks(owner_session)} == {"model-b"}


def test_only_the_chunks_of_a_changed_document_are_embedded_after_a_reingest(
    owner_session: Session, knowledge: Path, frozen_clock: FrozenClock
) -> None:
    embedder = FakeEmbedder(["vpn"])
    embed_chunks(owner_session, embedder)
    write_doc(knowledge, "KB-002", "# VPN\n\nCài vpn trên điện thoại.\n", visibility="public")
    ingest_knowledge(owner_session, knowledge, clock=frozen_clock)

    assert embed_chunks(owner_session, embedder) == 1
    assert "Cài vpn trên điện thoại." in embedder.passage_calls[-1][0]


def test_chunks_are_embedded_in_batches_of_a_fixed_size(
    owner_session: Session, tmp_path: Path, frozen_clock: FrozenClock
) -> None:
    sections = "".join(f"## Mục {n}\n\nNội dung {n}.\n\n" for n in range(CHUNKS_PER_EMBED_CALL + 3))
    write_doc(tmp_path, "KB-001", f"# Lớn\n\n{sections}", visibility="public")
    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)
    embedder = FakeEmbedder(["vpn"])

    embed_chunks(owner_session, embedder)

    assert [len(batch) for batch in embedder.passage_calls] == [CHUNKS_PER_EMBED_CALL, 3]


def test_an_embedder_that_returns_the_wrong_number_of_vectors_is_an_error(
    owner_session: Session, knowledge: Path
) -> None:
    class Broken(FakeEmbedder):
        def embed_passages(self, texts):
            return super().embed_passages(texts)[:-1]

    with pytest.raises(DomainError, match="vector count"):
        embed_chunks(owner_session, Broken(["vpn"]))


def test_the_document_title_is_part_of_the_searchable_text(
    owner_session: Session, knowledge: Path
) -> None:
    first = chunks(owner_session)[0]

    assert first.text_norm == normalize("Tài liệu KB-001 Mật khẩu > Quên mật khẩu Đặt lại ở cổng.")


def test_a_title_change_alone_re_ingests_the_document_with_the_new_text(
    owner_session: Session, knowledge: Path, frozen_clock: FrozenClock
) -> None:
    write_doc(knowledge, "KB-002", "# VPN\n\nCài vpn.\n", visibility="public", title="Mạng riêng")

    report = ingest_knowledge(owner_session, knowledge, clock=frozen_clock)

    assert report.updated == ("KB-002",)
    document = owner_session.scalars(select(Document).where(Document.code == "KB-002")).one()
    texts = [c.text_norm for c in chunks(owner_session) if c.document_id == document.id]
    assert all("mang rieng" in text for text in texts)


def test_the_chunking_version_was_raised_when_the_title_entered_the_searchable_text() -> None:
    # Stored chunks of version 1 lack the title; a document is rebuilt only when its hash changes
    assert ingest.CHUNKING_VERSION == 2


def test_a_stored_content_hash_depends_on_the_chunking_version(
    owner_session: Session, knowledge: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from helpdesk.services.knowledge.markdown import parse_markdown

    document = parse_markdown("kb.md", (knowledge / "kb-001.md").read_text(encoding="utf-8"))
    before = ingest.content_hash(document)
    monkeypatch.setattr(ingest, "CHUNKING_VERSION", ingest.CHUNKING_VERSION + 1)

    assert ingest.content_hash(document) != before
