"""Builds small Word and PDF files for the ingest tests, with no binary fixture in the repo."""

from io import BytesIO
from pathlib import Path

from docx import Document
from docx.document import Document as DocxDocument

HEADING = "heading"
LIST_ITEM = "list"
TABLE = "table"
PARAGRAPH = "paragraph"
TITLE = "title"


def docx_bytes(items: list[tuple[str, object]]) -> bytes:
    """Items are ``(kind, value)``: heading values are ``(level, text)``, a table is a list of
    rows, the rest are text."""
    document = Document()
    for kind, value in items:
        if kind == HEADING:
            level, text = value  # type: ignore[misc]
            document.add_heading(text, level=level)
        elif kind == TITLE:
            document.add_heading(str(value), level=0)
        elif kind == LIST_ITEM:
            document.add_paragraph(str(value), style="List Bullet")
        elif kind == TABLE:
            _add_table(document, value)  # type: ignore[arg-type]
        else:
            document.add_paragraph(str(value))
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _add_table(document: DocxDocument, rows: list[list[str]]) -> None:
    table = document.add_table(rows=len(rows), cols=len(rows[0]))
    for row_index, row in enumerate(rows):
        for column, text in enumerate(row):
            table.cell(row_index, column).text = text


def write_docx(path: Path, items: list[tuple[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(docx_bytes(items))


def pdf_bytes(pages: list[list[str]]) -> bytes:
    """A text PDF: one string per line. Characters are mapped to one-byte codes through a
    ToUnicode map, so any Unicode text survives without embedding a font."""
    codes: dict[str, int] = {}
    for page in pages:
        for line in page:
            for char in line:
                codes.setdefault(char, len(codes) + 1)
    if len(codes) > 255:
        raise ValueError("too many distinct characters for a one-byte font")
    objects: list[bytes] = []
    page_ids = [5 + 2 * index for index in range(len(pages))]
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /ToUnicode 4 0 R >>")
    cmap = _to_unicode_cmap(codes).encode()
    objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(cmap), cmap))
    for index, page in enumerate(pages):
        stream = _page_stream(page, codes).encode()
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {page_ids[index] + 1}"
            f" 0 R /Resources << /Font << /F1 3 0 R >> >> >>".encode()
        )
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
    return _assemble(objects)


def _page_stream(lines: list[str], codes: dict[str, int]) -> str:
    parts = ["BT /F1 12 Tf 14 TL 72 770 Td"]
    for line in lines:
        hex_text = "".join(f"{codes[char]:02X}" for char in line)
        parts.append(f"<{hex_text}> Tj T*")
    parts.append("ET")
    return "\n".join(parts)


def _to_unicode_cmap(codes: dict[str, int]) -> str:
    pairs = "\n".join(f"<{code:02X}> <{ord(char):04X}>" for char, code in codes.items())
    return (
        "/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
        "/CMapName /Adobe-Identity-UCS def /CMapType 2 def\n"
        "1 begincodespacerange <00> <FF> endcodespacerange\n"
        f"{len(codes)} beginbfchar\n{pairs}\nendbfchar\n"
        "endcmap CMapName currentdict /CMap defineresource pop end end"
    )


def _assemble(objects: list[bytes]) -> bytes:
    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref_at = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref_at,
    )
    return bytes(out)


def write_pdf(path: Path, pages: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pdf_bytes(pages))
