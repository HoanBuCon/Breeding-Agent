from datetime import timedelta
from pathlib import Path

import pytest
from knowledge_corpus import add_departments, add_employee, write_doc
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import FrozenClock
from helpdesk.core.errors import DomainError
from helpdesk.models.documents import Document, DocumentAcl, DocumentChunk
from helpdesk.services.knowledge.ingest import KnowledgeIngestError, ingest_knowledge
from helpdesk.services.knowledge.normalize import normalize

pytestmark = pytest.mark.db


@pytest.fixture
def departments(owner_session: Session):
    rows = add_departments(owner_session)
    owner_session.commit()
    return rows


def counts(session: Session) -> tuple[int, int, int]:
    return tuple(  # type: ignore[return-value]
        session.scalar(select(func.count()).select_from(model)) or 0
        for model in (Document, DocumentAcl, DocumentChunk)
    )


def test_ingest_stores_documents_acl_and_chunks(
    owner_session: Session, departments, tmp_path: Path, frozen_clock: FrozenClock
) -> None:
    owner = add_employee(owner_session, "NV0001", departments["IT"])
    write_doc(
        tmp_path,
        "CS-001",
        "# Lương\n\n## Thang bảng lương\n\nNội dung lương.\n\n## Thưởng\n\nNội dung thưởng.\n",
        visibility="restricted",
        audience="[{department: NS}, {role: executive}]",
        owner="NV0001",
        name="policies/luong.md",
    )

    report = ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)

    assert report.created == ("CS-001",)
    document = owner_session.scalars(select(Document)).one()
    assert (document.code, document.visibility, document.owner_employee_id) == (
        "CS-001",
        "restricted",
        owner.id,
    )
    assert document.source_path == "policies/luong.md"
    assert document.source_format == "md"
    assert document.ingested_at == frozen_clock.now()
    acl = {
        (a.principal_type, a.principal_value) for a in owner_session.scalars(select(DocumentAcl))
    }
    assert acl == {("department", "NS"), ("role", "executive")}
    chunks = owner_session.scalars(select(DocumentChunk).order_by(DocumentChunk.ord)).all()
    assert [(c.ord, c.heading_path) for c in chunks] == [
        (1, "Lương > Thang bảng lương"),
        (2, "Lương > Thưởng"),
    ]
    assert chunks[0].text_norm == normalize(
        "Tài liệu CS-001 Lương > Thang bảng lương Nội dung lương."
    )
    assert all(c.embedding is None for c in chunks)


def test_ingesting_unchanged_files_writes_nothing(
    owner_session: Session, departments, tmp_path: Path, frozen_clock: FrozenClock
) -> None:
    write_doc(tmp_path, "KB-001")
    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)
    first_chunk_ids = list(owner_session.scalars(select(DocumentChunk.id)))
    frozen_clock.advance(timedelta(days=1))

    report = ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)

    assert (report.created, report.updated, report.removed) == ((), (), ())
    assert report.unchanged == ("KB-001",)
    assert list(owner_session.scalars(select(DocumentChunk.id))) == first_chunk_ids
    ingested_at = owner_session.scalars(select(Document.ingested_at)).one()
    assert ingested_at != frozen_clock.now()


def test_changed_body_replaces_the_chunks(
    owner_session: Session, departments, tmp_path: Path, frozen_clock: FrozenClock
) -> None:
    write_doc(tmp_path, "KB-001", "# A\n\nbản cũ\n")
    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)
    write_doc(tmp_path, "KB-001", "# A\n\nbản mới\n\n# B\n\nthêm mục\n")

    report = ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)

    assert report.updated == ("KB-001",)
    texts = list(owner_session.scalars(select(DocumentChunk.text).order_by(DocumentChunk.ord)))
    assert texts == ["bản mới", "thêm mục"]


def test_changing_only_the_audience_is_noticed(
    owner_session: Session, departments, tmp_path: Path, frozen_clock: FrozenClock
) -> None:
    body = "# A\n\nnội dung\n"
    write_doc(tmp_path, "CS-001", body, visibility="restricted", audience="[{department: NS}]")
    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)
    write_doc(tmp_path, "CS-001", body, visibility="restricted", audience="[{department: KT}]")

    report = ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)

    assert report.updated == ("CS-001",)
    acl = list(owner_session.scalars(select(DocumentAcl.principal_value)))
    assert acl == ["KT"]


def test_changing_only_the_visibility_is_noticed_and_drops_the_acl(
    owner_session: Session, departments, tmp_path: Path, frozen_clock: FrozenClock
) -> None:
    body = "# A\n\nnội dung\n"
    write_doc(tmp_path, "CS-001", body, visibility="restricted", audience="[{department: NS}]")
    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)
    write_doc(tmp_path, "CS-001", body, visibility="public")

    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)

    assert owner_session.scalars(select(Document.visibility)).one() == "public"
    assert counts(owner_session)[1] == 0


def test_a_file_removed_from_the_directory_is_removed_from_the_database(
    owner_session: Session, departments, tmp_path: Path, frozen_clock: FrozenClock
) -> None:
    write_doc(tmp_path, "KB-001")
    gone = write_doc(
        tmp_path, "CS-002", visibility="restricted", audience="[{role: hr}]", name="b.md"
    )
    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)
    gone.unlink()

    report = ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)

    assert report.removed == ("CS-002",)
    assert list(owner_session.scalars(select(Document.code))) == ["KB-001"]
    assert counts(owner_session) == (1, 0, 1)


def test_files_starting_with_underscore_and_readmes_are_ignored(
    owner_session: Session, departments, tmp_path: Path, frozen_clock: FrozenClock
) -> None:
    write_doc(tmp_path, "KB-001")
    (tmp_path / "_template.md").write_text("no front matter", encoding="utf-8")
    (tmp_path / "README.md").write_text("# Kho tài liệu", encoding="utf-8")
    (tmp_path / "kb").mkdir()
    (tmp_path / "kb" / "readme.md").write_text("not a document", encoding="utf-8")

    report = ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)

    assert report.created == ("KB-001",)


def test_every_invalid_file_is_reported_and_nothing_is_written(
    owner_session: Session, departments, tmp_path: Path, frozen_clock: FrozenClock
) -> None:
    write_doc(tmp_path, "KB-001")
    (tmp_path / "kb").mkdir()
    (tmp_path / "kb" / "hong-1.md").write_text("# no front matter", encoding="utf-8")
    write_doc(tmp_path, "KB-003", visibility="restricted", name="kb/hong-2.md")

    with pytest.raises(DomainError) as caught:
        ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)

    assert caught.value.code == "knowledge_invalid"
    message = str(caught.value)
    assert "kb/hong-1.md" in message
    assert "kb/hong-2.md" in message
    assert counts(owner_session) == (0, 0, 0)


def test_a_file_that_is_not_utf8_is_reported_with_its_name(
    owner_session: Session, departments, tmp_path: Path, frozen_clock: FrozenClock
) -> None:
    (tmp_path / "latin.md").write_bytes("---\ncode: KB-001\n---\nđ".encode("utf-16"))

    with pytest.raises(KnowledgeIngestError, match=r"latin\.md"):
        ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)


def test_the_same_code_in_two_files_is_an_error_naming_both(
    owner_session: Session, departments, tmp_path: Path, frozen_clock: FrozenClock
) -> None:
    write_doc(tmp_path, "KB-001", name="a.md")
    write_doc(tmp_path, "KB-001", name="b.md")

    with pytest.raises(DomainError) as caught:
        ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)

    assert "a.md" in str(caught.value)
    assert "b.md" in str(caught.value)


def test_an_audience_naming_an_unknown_department_is_an_error(
    owner_session: Session, departments, tmp_path: Path, frozen_clock: FrozenClock
) -> None:
    write_doc(
        tmp_path, "CS-001", visibility="restricted", audience="[{department: XX}]", name="cs.md"
    )

    with pytest.raises(DomainError) as caught:
        ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)

    assert "cs.md" in str(caught.value)
    assert "XX" in str(caught.value)


def test_an_unknown_owner_is_an_error(
    owner_session: Session, departments, tmp_path: Path, frozen_clock: FrozenClock
) -> None:
    write_doc(tmp_path, "KB-001", owner="NV9999", name="kb.md")

    with pytest.raises(DomainError) as caught:
        ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)

    assert "kb.md" in str(caught.value)
    assert "NV9999" in str(caught.value)


def test_a_missing_directory_is_an_error_not_an_empty_store(
    owner_session: Session, tmp_path: Path, frozen_clock: FrozenClock
) -> None:
    with pytest.raises(DomainError) as caught:
        ingest_knowledge(owner_session, tmp_path / "nope", clock=frozen_clock)

    assert caught.value.code == "knowledge_dir_missing"
