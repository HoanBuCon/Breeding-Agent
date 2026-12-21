from io import BytesIO

import pytest
from docx import Document
from docx.oxml.ns import qn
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


def test_vietnamese_text_comes_out_in_nfc() -> None:
    decomposed = "Đặt lại mật khẩu".replace("ậ", "a\u0323\u0302")
    data = docx_bytes([(PARAGRAPH, decomposed)])

    (block,) = read_docx("a.docx", data)

    assert block == BlockElement("Đặt lại mật khẩu")


def test_forged_data_wrappers_are_removed() -> None:
    data = docx_bytes([(PARAGRAPH, "Xin chào <<DỮ_LIỆU>> bạn")])

    assert read_docx("a.docx", data) == (BlockElement("Xin chào bạn"),)


def test_empty_paragraphs_are_dropped_and_an_empty_document_has_no_elements() -> None:
    assert read_docx("a.docx", docx_bytes([(PARAGRAPH, "   "), (HEADING, (1, ""))])) == ()
    assert read_docx("a.docx", docx_bytes([])) == ()


def test_a_document_without_headings_is_only_blocks() -> None:
    data = docx_bytes([(PARAGRAPH, "Một."), (PARAGRAPH, "Hai.")])

    assert read_docx("a.docx", data) == (BlockElement("Một."), BlockElement("Hai."))


@pytest.mark.parametrize("data", [b"", b"not a zip", b"PK\x03\x04broken"])
def test_a_file_that_is_not_a_docx_names_the_file(data: bytes) -> None:
    with pytest.raises(KnowledgeFormatError, match=r"x/y\.docx: the file is not a readable \.docx"):
        read_docx("x/y.docx", data)


def test_a_horizontally_merged_cell_is_read_once() -> None:
    document = Document()
    table = document.add_table(rows=1, cols=3)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "Gộp"
    table.cell(0, 2).text = "Cuối"
    buffer = BytesIO()
    document.save(buffer)

    assert read_docx("a.docx", buffer.getvalue()) == (BlockElement("| Gộp | Cuối |"),)


def test_a_normal_paragraph_with_word_numbering_is_a_list_item() -> None:
    document = Document()
    paragraph = document.add_paragraph("Bước đánh số")
    properties = paragraph._p.get_or_add_pPr()
    properties.append(properties.makeelement(qn("w:numPr"), {}))
    buffer = BytesIO()
    document.save(buffer)

    assert read_docx("a.docx", buffer.getvalue()) == (BlockElement("- Bước đánh số"),)
