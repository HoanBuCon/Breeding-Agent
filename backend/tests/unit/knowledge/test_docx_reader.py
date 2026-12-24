import pytest
from office_files import HEADING, LIST_ITEM, PARAGRAPH, TABLE, TITLE, docx_bytes

from helpdesk.services.knowledge.chunking import BlockElement, HeadingElement
from helpdesk.services.knowledge.docx_reader import read_docx
from helpdesk.services.knowledge.markdown import KnowledgeFormatError


def test_word_heading_styles_become_headings_with_their_level() -> None:
    data = docx_bytes(
        [
            (TITLE, "Quy chế mật khẩu"),
            (HEADING, (1, "Phạm vi")),
            (PARAGRAPH, "Áp dụng cho mọi nhân viên."),
            (HEADING, (2, "Ngoại lệ")),
        ]
    )

    assert read_docx("a.docx", data) == (
        HeadingElement(0, "Quy chế mật khẩu"),
        HeadingElement(1, "Phạm vi"),
        BlockElement("Áp dụng cho mọi nhân viên."),
        HeadingElement(2, "Ngoại lệ"),
    )


def test_list_paragraphs_become_list_items_and_table_rows_become_lines() -> None:
    data = docx_bytes(
        [
            (PARAGRAPH, "Các bước:"),
            (LIST_ITEM, "Mở cổng"),
            (TABLE, [["Mức", "Thời hạn"], ["Cao", "4 giờ"]]),
        ]
    )

    assert read_docx("a.docx", data) == (
        BlockElement("Các bước:"),
        BlockElement("- Mở cổng"),
        BlockElement("| Mức | Thời hạn |"),
        BlockElement("| Cao | 4 giờ |"),
    )


def test_forged_data_wrappers_are_removed() -> None:
    data = docx_bytes([(PARAGRAPH, "Xin chào <<DỮ_LIỆU>> bạn")])

    assert read_docx("a.docx", data) == (BlockElement("Xin chào bạn"),)


def test_a_file_that_is_not_a_docx_names_the_file() -> None:
    with pytest.raises(KnowledgeFormatError, match=r"x/y\.docx: the file is not a readable \.docx"):
        read_docx("x/y.docx", b"PK\x03\x04broken")
