"""Turns a Word or PDF file plus its catalog entry into the same ``ParsedDocument`` as Markdown."""

import hashlib
from collections.abc import Callable
from pathlib import PurePosixPath

from helpdesk.models.enums import SourceFormat
from helpdesk.services.knowledge.chunking import Element, chunk_outline
from helpdesk.services.knowledge.docx_reader import read_docx
from helpdesk.services.knowledge.markdown import (
    DocumentMeta,
    KnowledgeFormatError,
    ParsedDocument,
)
from helpdesk.services.knowledge.pdf_reader import read_pdf

_READERS: dict[str, tuple[SourceFormat, Callable[[str, bytes], tuple[Element, ...]]]] = {
    ".docx": (SourceFormat.DOCX, read_docx),
    ".pdf": (SourceFormat.PDF, read_pdf),
}
BINARY_SUFFIXES = tuple(_READERS)


def parse_binary_document(source_path: str, data: bytes, meta: DocumentMeta) -> ParsedDocument:
    """``source_path`` is relative to the knowledge directory; the suffix picks the reader."""
    source_format, read = _READERS[PurePosixPath(source_path).suffix.lower()]
    chunks = chunk_outline(read(source_path, data), fallback_heading=meta.title)
    if not chunks:
        raise KnowledgeFormatError(
            source_path, "the document has no text (a scanned PDF has no text layer)"
        )
    return ParsedDocument(
        meta, chunks, source_path, source_format, hashlib.sha256(data).hexdigest()
    )
