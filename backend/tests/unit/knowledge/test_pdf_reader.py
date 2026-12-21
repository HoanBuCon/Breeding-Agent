from io import BytesIO

import pytest
from office_files import pdf_bytes
from pypdf import PdfReader, PdfWriter

from helpdesk.services.knowledge.chunking import BlockElement, HeadingElement
from helpdesk.services.knowledge.markdown import KnowledgeFormatError
from helpdesk.services.knowledge.pdf_reader import read_pdf


def read(*pages: list[str]):
    return read_pdf("a.pdf", pdf_bytes(list(pages)))


@pytest.mark.parametrize(
    ("line", "level"),
    [
        ("Phần I", 1),
        ("Chương 2: Quy định chung", 2),
        ("Mục 3 - Thiết bị", 3),
        ("Điều 4. Phạm vi áp dụng", 4),
        ("ĐIỀU 5.", 4),
        ("1.2 Quy trình xử lý", 2),
        ("2.1.3 Cấp quyền", 3),
        ("3. TỔNG QUAN", 1),
    ],
)
def test_heading_lines_are_recognised(line: str, level: int) -> None:
    assert read(["Mở đầu.", line, "Nội dung."]) == (
        BlockElement("Mở đầu."),
        HeadingElement(level, line),
        BlockElement("Nội dung."),
    )


@pytest.mark.parametrize(
    "line",
    [
        "Điều này áp dụng cho mọi người",
        "Điều 3 của quy chế này quy định về việc đổi mật khẩu định kỳ cho nhân viên",
        "1.2 quy trình viết thường",
        "1.2 Câu kết thúc bằng dấu chấm.",
        "1. Mở Outlook",
        "Mật khẩu dài ít nhất 12 ký tự",
    ],
)
def test_ordinary_lines_are_not_headings(line: str) -> None:
    assert read([line]) == (BlockElement(line),)


def test_lines_join_into_a_paragraph_and_list_items_stay_apart() -> None:
    elements = read(
        ["Nhân viên phải đổi", "mật khẩu định kỳ.", "- Mật khẩu mới", "- Khác cũ", "1. Mở cổng"]
    )

    assert elements == (
        BlockElement("Nhân viên phải đổi mật khẩu định kỳ."),
        BlockElement("- Mật khẩu mới"),
        BlockElement("- Khác cũ"),
        BlockElement("1. Mở cổng"),
    )


def test_a_paragraph_continues_across_a_page_break_and_page_numbers_are_dropped() -> None:
    assert read(["Đoạn văn kéo dài", "12"], ["sang trang sau.", "Trang 2"]) == (
        BlockElement("Đoạn văn kéo dài sang trang sau."),
    )


def test_vietnamese_diacritics_survive() -> None:
    text = "Quyền truy cập ổ đĩa chung được cấp theo phòng ban"

    assert read([text]) == (BlockElement(text),)


def test_a_document_without_headings_is_only_blocks() -> None:
    assert read(["Một dòng văn bản."]) == (BlockElement("Một dòng văn bản."),)


def test_a_page_without_text_gives_no_elements() -> None:
    assert read([]) == ()


@pytest.mark.parametrize("data", [b"", b"not a pdf", b"%PDF-1.4\ngarbage"])
def test_a_file_that_is_not_a_pdf_names_the_file(data: bytes) -> None:
    with pytest.raises(KnowledgeFormatError, match=r"x/y\.pdf: the file is not a readable PDF"):
        read_pdf("x/y.pdf", data)


def test_typographic_bullets_become_list_items() -> None:
    assert read(["\u2022 Mật khẩu mới", "\u2013 Khác cũ"]) == (
        BlockElement("- Mật khẩu mới"),
        BlockElement("- Khác cũ"),
    )


def test_an_encrypted_pdf_is_refused() -> None:
    writer = PdfWriter(clone_from=PdfReader(BytesIO(pdf_bytes([["Nội dung"]]))))
    writer.encrypt("secret", algorithm="RC4-128")
    buffer = BytesIO()
    writer.write(buffer)

    with pytest.raises(KnowledgeFormatError, match="encrypted"):
        read_pdf("a.pdf", buffer.getvalue())
