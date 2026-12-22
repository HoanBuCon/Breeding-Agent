"""Reads a Word document into headings and blocks (FR-DOC-02).

Headings come from the Word styles ``Title`` and ``Heading 1`` to ``Heading 9``. Paragraphs in a
list style, or with a numbering property, become list items; each table row becomes one line.
Headers, footers, footnotes, text boxes, images and nested tables are not read.
"""

import re
from collections.abc import Sequence
from io import BytesIO
from zipfile import BadZipFile

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from docx.oxml.ns import qn
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph

from helpdesk.services.knowledge.chunking import BlockElement, Element, HeadingElement
from helpdesk.services.knowledge.markdown import KnowledgeFormatError
from helpdesk.services.knowledge.text_clean import clean_line

_HEADING_STYLE = re.compile(r"^Heading (\d)$")
_TITLE_STYLE = "Title"
_TITLE_LEVEL = 0
_LIST_STYLE_PREFIX = "List"
_LIST_MARKER = "- "
_CELL_SEPARATOR = " | "


def read_docx(source_path: str, data: bytes) -> tuple[Element, ...]:
    try:
        document = Document(BytesIO(data))
    except (BadZipFile, PackageNotFoundError, KeyError, ValueError) as error:
        raise KnowledgeFormatError(source_path, "the file is not a readable .docx") from error
    elements: list[Element] = []
    for item in document.iter_inner_content():
        if isinstance(item, Paragraph):
            element = _paragraph_element(item)
            if element is not None:
                elements.append(element)
        else:
            elements.extend(_table_rows(item))
    return tuple(elements)


def _paragraph_element(paragraph: Paragraph) -> Element | None:
    text = clean_line(paragraph.text)
    if not text:
        return None
    level = _heading_level(paragraph)
    if level is not None:
        return HeadingElement(level, text)
    if _is_list_item(paragraph):
        return BlockElement(f"{_LIST_MARKER}{text}")
    return BlockElement(text)


def _heading_level(paragraph: Paragraph) -> int | None:
    name = paragraph.style.name if paragraph.style is not None and paragraph.style.name else ""
    if name == _TITLE_STYLE:
        return _TITLE_LEVEL
    match = _HEADING_STYLE.match(name)
    return int(match.group(1)) if match else None


def _is_list_item(paragraph: Paragraph) -> bool:
    style = paragraph.style.name if paragraph.style is not None and paragraph.style.name else ""
    properties = paragraph._p.pPr
    has_numbering = properties is not None and properties.find(qn("w:numPr")) is not None
    return style.startswith(_LIST_STYLE_PREFIX) or has_numbering


def _table_rows(table: Table) -> list[Element]:
    rows: list[Element] = []
    for row in table.rows:
        cells = [clean_line(cell.text) for cell in _distinct_cells(row.cells)]
        if any(cells):
            rows.append(BlockElement(f"| {_CELL_SEPARATOR.join(cells)} |"))
    return rows


def _distinct_cells(cells: Sequence[_Cell]) -> list[_Cell]:
    """A horizontally merged cell is listed once per column it spans."""
    distinct: list[_Cell] = []
    for cell in cells:
        if not distinct or distinct[-1]._tc is not cell._tc:
            distinct.append(cell)
    return distinct
