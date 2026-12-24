from io import BytesIO

import pytest
from office_files import pdf_bytes
from pypdf import PdfReader, PdfWriter

from helpdesk.services.knowledge.chunking import BlockElement, HeadingElement
from helpdesk.services.knowledge.markdown import KnowledgeFormatError
from helpdesk.services.knowledge.pdf_reader import read_pdf


def read(*pages: list[str]):
    return read_pdf("a.pdf", pdf_bytes(list(pages)))


def test_heading_lines_are_recognised() -> None:
    for line, level in (
        ("Chương 2: Quy định chung", 2),
        ("ĐIỀU 5.", 4),
        ("2.1.3 Cấp quyền", 3),
        ("3. TỔNG QUAN", 1),
    ):
        assert read(["Mở đầu.", line, "Nội dung."]) == (
            BlockElement("Mở đầu."),
            HeadingElement(level, line),
            BlockElement("Nội dung."),
        ), line


def test_ordinary_lines_are_not_headings() -> None:
    for line in (
        "Điều này áp dụng cho mọi người",
        "1.2 quy trình viết thường",
        "1.2 Câu kết thúc bằng dấu chấm.",
        "1. Mở Outlook",
    ):
        assert read([line]) == (BlockElement(line),)


def test_lines_join_into_a_paragraph_and_list_items_stay_apart() -> None:
    elements = read(
        [
            "Nhân viên phải đổi",
            "mật khẩu định kỳ.",
            "\u2022 Mật khẩu mới",
            "- Khác cũ",
            "1. Mở cổng",
        ]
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


def test_a_file_that_is_not_a_pdf_names_the_file() -> None:
    with pytest.raises(KnowledgeFormatError, match=r"x/y\.pdf: the file is not a readable PDF"):
        read_pdf("x/y.pdf", b"%PDF-1.4\ngarbage")


def test_an_encrypted_pdf_is_refused() -> None:
    writer = PdfWriter(clone_from=PdfReader(BytesIO(pdf_bytes([["Nội dung"]]))))
    writer.encrypt("secret", algorithm="RC4-128")
    buffer = BytesIO()
    writer.write(buffer)

    with pytest.raises(KnowledgeFormatError, match="encrypted"):
        read_pdf("a.pdf", buffer.getvalue())
