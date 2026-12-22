"""Reads a text-based PDF into headings and blocks (FR-DOC-02).

A PDF has no structure, so headings are recovered from the line text, deterministically:

- ``Phần``, ``Chương``, ``Mục`` or ``Điều`` followed by a number (Arabic or Roman) and then
  nothing, or a ``.``, ``:`` or dash and a title: levels 1, 2, 3 and 4.
- A multi-level number such as ``1.2`` or ``2.1.3`` followed by a short title that starts with a
  capital and does not end in punctuation: level 2 or 3, the count of numbers.
- ``1.`` followed by a title in capitals only: level 1.

Other lines join into paragraphs until a blank line, a heading or a list item. Lines starting with
a bullet become list items, ``1.`` or ``1)`` steps stay as they are. A line that is only a page
number is dropped. Scanned pages (no text layer), images and tables are not recovered.
"""

import re
from collections.abc import Iterable
from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from helpdesk.services.knowledge.chunking import BlockElement, Element, HeadingElement
from helpdesk.services.knowledge.markdown import KnowledgeFormatError
from helpdesk.services.knowledge.text_clean import clean_line

MAX_HEADING_CHARS = 100

_LEGAL_HEADING_LEVELS = {"phần": 1, "chương": 2, "mục": 3, "điều": 4}
_LEGAL_HEADING = re.compile(
    r"^(?P<word>Phần|Chương|Mục|Điều)\s+(?:\d+|[IVXLC]+)\s*(?:[.:\-–]\s*\S.*|[.:])?$",
    re.IGNORECASE,
)
_NUMBERED_HEADING = re.compile(r"^(?P<number>\d+(?:\.\d+)+)\.?\s+(?P<title>\S.*)$")
_TOP_NUMBERED_HEADING = re.compile(r"^\d+\.\s+(?P<title>\S.*)$")
# Hyphen, asterisk, bullet, en dash, middle dot, small square, black circle
_BULLET = re.compile("^[-*\u2022\u2013\u00b7\u25aa\u25cf]\\s+(?P<item>\\S.*)$")
_NUMBERED_STEP = re.compile(r"^\d+[.)]\s+\S")
_PAGE_NUMBER = re.compile(r"^(?:Trang\s+)?\d{1,4}(?:\s*/\s*\d{1,4})?$", re.IGNORECASE)
_SENTENCE_END = (".", ",", ";", ":")
_LIST_MARKER = "- "


def read_pdf(source_path: str, data: bytes) -> tuple[Element, ...]:
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise KnowledgeFormatError(source_path, "the PDF is encrypted")
        pages = [page.extract_text() or "" for page in reader.pages]
    except PyPdfError as error:
        raise KnowledgeFormatError(source_path, "the file is not a readable PDF") from error
    lines = [clean_line(line) for page in pages for line in page.splitlines()]
    return _elements(line for line in lines if not _PAGE_NUMBER.match(line))


def _elements(lines: Iterable[str]) -> tuple[Element, ...]:
    elements: list[Element] = []
    paragraph: list[str] = []

    def close_paragraph() -> None:
        if paragraph:
            elements.append(BlockElement(" ".join(paragraph)))
            paragraph.clear()

    for line in lines:
        if not line:
            close_paragraph()
            continue
        level = _heading_level(line)
        if level is not None:
            close_paragraph()
            elements.append(HeadingElement(level, line))
            continue
        bullet = _BULLET.match(line)
        if bullet is not None or _NUMBERED_STEP.match(line):
            close_paragraph()
            paragraph.append(f"{_LIST_MARKER}{bullet.group('item')}" if bullet else line)
            continue
        paragraph.append(line)
    close_paragraph()
    return tuple(elements)


def _heading_level(line: str) -> int | None:
    if len(line) > MAX_HEADING_CHARS:
        return None
    legal = _LEGAL_HEADING.match(line)
    if legal is not None:
        return _LEGAL_HEADING_LEVELS[legal.group("word").lower()]
    numbered = _NUMBERED_HEADING.match(line)
    if numbered is not None:
        title = numbered.group("title")
        looks_like_title = title[0].isupper() and not title.endswith(_SENTENCE_END)
        return min(numbered.group("number").count(".") + 1, 6) if looks_like_title else None
    top = _TOP_NUMBERED_HEADING.match(line)
    if top is not None and top.group("title").isupper():
        return 1
    return None
