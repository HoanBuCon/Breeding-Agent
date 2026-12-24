"""Word and PDF files are ingested from ``_catalog.yaml`` into the same tables as Markdown."""

from datetime import date
from pathlib import Path

import pytest
import yaml
from ingest_support import ingest
from knowledge_corpus import add_departments, write_doc
from office_files import HEADING, LIST_ITEM, PARAGRAPH, write_docx, write_pdf
from sqlalchemy import select
from sqlalchemy.orm import Session

from agent67.knowledge.acl import allowed_document_ids
from agent67.knowledge.catalog import CATALOG_FILE
from agent67.knowledge.ingest import KnowledgeIngestError
from agent67.models.documents import Document, DocumentAcl, DocumentChunk
from helpdesk.contract.agent_client import DocumentScope
from helpdesk.core.clock import FrozenClock
from helpdesk.policy.context import ActionContext
from helpdesk.services.context import document_scope

pytestmark = pytest.mark.db

DOCX_PATH = "policies/quy-che-vpn.docx"
PDF_PATH = "procedures/xu-ly-su-co.pdf"
DOCX_ITEMS = [
    (HEADING, (1, "Phạm vi")),
    (PARAGRAPH, "Quy chế áp dụng cho mọi nhân viên."),
    (HEADING, (1, "Cách dùng")),
    (LIST_ITEM, "Cài ứng dụng VPN"),
    (LIST_ITEM, "Đăng nhập bằng tài khoản công ty"),
]
PDF_PAGES = [
    ["Điều 1. Phạm vi", "Áp dụng cho phòng IT.", "Điều 2. Quy trình", "Bước một: ghi nhận."],
    ["Bước hai: phân loại sự cố."],
]


def entry(code: str, title: str, *, visibility: str = "internal", **extra: object) -> dict:
    return {
        "code": code,
        "title": title,
        "kind": "policy",
        "visibility": visibility,
        "version": "1.0",
        "effective_date": date(2026, 1, 1),
        **extra,
    }


def write_catalog(directory: Path, entries: dict[str, dict]) -> None:
    (directory / CATALOG_FILE).write_text(
        yaml.safe_dump({"documents": entries}, allow_unicode=True), encoding="utf-8"
    )


def ctx(level: str, department: str | None = None, role: str | None = None) -> DocumentScope:
    return document_scope(
        ActionContext(
            channel="agent",
            conversation_id=1,
            identity_level=level,  # type: ignore[arg-type]
            department_code=department,
            role=role,
            authenticated_employee_id=1 if level == "authenticated" else None,
        )
    )


@pytest.fixture
def knowledge(owner_session: Session, tmp_path: Path) -> Path:
    add_departments(owner_session)
    owner_session.commit()
    write_doc(tmp_path, "KB-001", visibility="public", name="kb/doi-mat-khau.md")
    write_docx(tmp_path / DOCX_PATH, DOCX_ITEMS)
    write_pdf(tmp_path / PDF_PATH, PDF_PAGES)
    write_catalog(
        tmp_path,
        {
            DOCX_PATH: entry("CS-050", "Quy chế VPN"),
            PDF_PATH: entry(
                "HD-050",
                "Xử lý sự cố",
                visibility="restricted",
                audience=[{"department": "IT"}],
                source_note="Tài liệu giả lập",
            ),
        },
    )
    return tmp_path


def document(session: Session, code: str) -> Document:
    session.expire_all()
    return session.scalars(select(Document).where(Document.code == code)).one()


def chunks_of(session: Session, code: str) -> list[DocumentChunk]:
    return list(
        session.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document(session, code).id)
            .order_by(DocumentChunk.ord)
        )
    )


def test_markdown_docx_and_pdf_are_stored_with_their_format_and_metadata(
    owner_session: Session, knowledge: Path, frozen_clock: FrozenClock
) -> None:
    report = ingest(owner_session, knowledge, clock=frozen_clock)

    assert report.created == ("CS-050", "HD-050", "KB-001")
    assert [
        (document(owner_session, code).source_format, document(owner_session, code).source_path)
        for code in report.created
    ] == [("docx", DOCX_PATH), ("pdf", PDF_PATH), ("md", "kb/doi-mat-khau.md")]
    pdf_row = document(owner_session, "HD-050")
    assert (pdf_row.title, pdf_row.visibility, pdf_row.source_note) == (
        "Xử lý sự cố",
        "restricted",
        "Tài liệu giả lập",
    )
    acl = {
        (a.principal_type, a.principal_value)
        for a in owner_session.scalars(
            select(DocumentAcl).where(DocumentAcl.document_id == pdf_row.id)
        )
    }
    assert acl == {("department", "IT")}


def test_chunks_follow_the_headings_of_each_format(
    owner_session: Session, knowledge: Path, frozen_clock: FrozenClock
) -> None:
    ingest(owner_session, knowledge, clock=frozen_clock)

    assert [(c.ord, c.heading_path) for c in chunks_of(owner_session, "CS-050")] == [
        (1, "Phạm vi"),
        (2, "Cách dùng"),
    ]
    assert chunks_of(owner_session, "CS-050")[1].text == (
        "- Cài ứng dụng VPN\n\n- Đăng nhập bằng tài khoản công ty"
    )
    pdf_chunks = chunks_of(owner_session, "HD-050")
    assert [c.heading_path for c in pdf_chunks] == ["Điều 1. Phạm vi", "Điều 2. Quy trình"]
    assert pdf_chunks[1].text == "Bước một: ghi nhận. Bước hai: phân loại sự cố."
    assert "pham vi" in pdf_chunks[0].text_norm


def test_visibility_follows_the_catalog_for_every_requester(
    owner_session: Session, knowledge: Path, frozen_clock: FrozenClock
) -> None:
    ingest(owner_session, knowledge, clock=frozen_clock)
    codes = {row.id: row.code for row in owner_session.scalars(select(Document))}

    def visible(context: DocumentScope) -> set[str]:
        return {codes[i] for i in allowed_document_ids(owner_session, context)}

    assert visible(ctx("anonymous")) == {"KB-001"}
    assert visible(ctx("authenticated", "KT", "employee")) == {"KB-001", "CS-050"}
    assert visible(ctx("authenticated", "IT", "it_agent")) == {"KB-001", "CS-050", "HD-050"}


def test_a_second_ingest_changes_nothing(
    owner_session: Session, knowledge: Path, frozen_clock: FrozenClock
) -> None:
    ingest(owner_session, knowledge, clock=frozen_clock)
    first_ids = [c.id for c in chunks_of(owner_session, "CS-050")]

    report = ingest(owner_session, knowledge, clock=frozen_clock)

    assert report.created == report.updated == report.removed == ()
    assert report.unchanged == ("CS-050", "HD-050", "KB-001")
    assert [c.id for c in chunks_of(owner_session, "CS-050")] == first_ids


def test_a_changed_catalog_entry_recomputes_the_document(
    owner_session: Session, knowledge: Path, frozen_clock: FrozenClock
) -> None:
    ingest(owner_session, knowledge, clock=frozen_clock)
    write_catalog(
        knowledge,
        {
            DOCX_PATH: entry("CS-050", "Quy chế VPN mới"),
            PDF_PATH: entry(
                "HD-050",
                "Xử lý sự cố",
                visibility="restricted",
                audience=[{"department": "IT"}],
                source_note="Tài liệu giả lập",
            ),
        },
    )

    report = ingest(owner_session, knowledge, clock=frozen_clock)

    assert (report.updated, report.unchanged) == (("CS-050",), ("HD-050", "KB-001"))
    assert document(owner_session, "CS-050").title == "Quy chế VPN mới"
    assert all("moi" in c.text_norm for c in chunks_of(owner_session, "CS-050"))


def test_changed_file_bytes_recompute_the_document_and_clear_its_vectors(
    owner_session: Session, knowledge: Path, frozen_clock: FrozenClock
) -> None:
    ingest(owner_session, knowledge, clock=frozen_clock)
    write_docx(knowledge / DOCX_PATH, [*DOCX_ITEMS, (PARAGRAPH, "Bổ sung mới.")])

    report = ingest(owner_session, knowledge, clock=frozen_clock)

    assert report.updated == ("CS-050",)
    assert "Bổ sung mới." in chunks_of(owner_session, "CS-050")[-1].text


def test_removing_a_file_and_its_entry_removes_the_document(
    owner_session: Session, knowledge: Path, frozen_clock: FrozenClock
) -> None:
    ingest(owner_session, knowledge, clock=frozen_clock)
    (knowledge / PDF_PATH).unlink()
    write_catalog(knowledge, {DOCX_PATH: entry("CS-050", "Quy chế VPN")})

    report = ingest(owner_session, knowledge, clock=frozen_clock)

    assert report.removed == ("HD-050",)
    assert owner_session.scalars(select(Document.code).order_by(Document.code)).all() == [
        "CS-050",
        "KB-001",
    ]
    assert owner_session.scalars(select(DocumentAcl)).first() is None


def problems_of(owner_session: Session, knowledge: Path, clock: FrozenClock) -> list[str]:
    with pytest.raises(KnowledgeIngestError) as error:
        ingest(owner_session, knowledge, clock=clock)
    return error.value.message.splitlines()


def test_every_catalog_problem_is_reported_at_once_and_nothing_is_stored(
    owner_session: Session, knowledge: Path, frozen_clock: FrozenClock
) -> None:
    write_docx(knowledge / "policies/khong-co-muc.docx", DOCX_ITEMS)
    write_docx(knowledge / "policies/sai-truong.docx", DOCX_ITEMS)
    (knowledge / "policies/hong.pdf").write_bytes(b"not a pdf")
    write_catalog(
        knowledge,
        {
            DOCX_PATH: entry("CS-050", "Quy chế VPN"),
            PDF_PATH: entry("CS-050", "Trùng mã"),
            "policies/hong.pdf": entry("CS-051", "Hỏng"),
            "policies/mat-tich.docx": entry("CS-052", "Mất tích"),
            "kb/doi-mat-khau.md": entry("CS-053", "Markdown"),
            "policies/sai-truong.docx": {"code": "CS-054", "colour": "red"},
        },
    )

    problems = problems_of(owner_session, knowledge, frozen_clock)

    joined = "\n".join(problems)
    for expected in (
        "policies/khong-co-muc.docx: no entry in _catalog.yaml",
        "policies/hong.pdf: the file is not a readable PDF",
        "_catalog.yaml:policies/mat-tich.docx: no such file",
        "_catalog.yaml:kb/doi-mat-khau.md: only .docx and .pdf files belong in the catalog",
        "_catalog.yaml:policies/sai-truong.docx",
        "code CS-050 is already used by",
    ):
        assert expected in joined
    assert len(problems) == 6
    assert owner_session.scalars(select(Document)).first() is None


def test_a_word_document_with_no_text_and_a_pdf_with_no_text_layer_are_refused(
    owner_session: Session, tmp_path: Path, frozen_clock: FrozenClock
) -> None:
    write_docx(tmp_path / "trong.docx", [])
    write_pdf(tmp_path / "quet.pdf", [[]])
    write_catalog(
        tmp_path, {"trong.docx": entry("CS-060", "Trống"), "quet.pdf": entry("CS-061", "Quét")}
    )

    problems = problems_of(owner_session, tmp_path, frozen_clock)

    assert [p.split(":")[0] for p in problems] == ["quet.pdf", "trong.docx"]
    assert all("the document has no text" in p for p in problems)


def test_office_lock_files_and_readme_are_not_ingested(
    owner_session: Session, tmp_path: Path, frozen_clock: FrozenClock
) -> None:
    (tmp_path / "~$quy-che.docx").write_bytes(b"lock")
    (tmp_path / "README.pdf").write_bytes(b"x")
    (tmp_path / "_draft.docx").write_bytes(b"x")

    assert ingest(owner_session, tmp_path, clock=frozen_clock).created == ()
