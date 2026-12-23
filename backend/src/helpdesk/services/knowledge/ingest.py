"""Loads ``knowledge/`` into the document tables (FR-DOC-02): Markdown files (metadata in the
front matter) and Word or PDF files (metadata in ``_catalog.yaml``).

Run it with the OWNER role: the application role may only read these tables. The caller owns
the transaction. Every file is parsed and checked before anything is written, so a bad file
leaves the store as it was.
"""

import hashlib
import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.errors import DomainError
from helpdesk.core.retrieval import Embedder
from helpdesk.models.documents import Document, DocumentAcl, DocumentChunk
from helpdesk.models.org import Department, Employee
from helpdesk.services.knowledge.binary_documents import BINARY_SUFFIXES, parse_binary_document
from helpdesk.services.knowledge.catalog import CATALOG_FILE, Catalog, read_catalog
from helpdesk.services.knowledge.markdown import (
    KnowledgeFormatError,
    ParsedDocument,
    parse_markdown,
)
from helpdesk.services.knowledge.passages import passage_text, search_text

# Part of every content hash: bump it when chunking or the text built from a chunk changes, so
# stored chunks are rebuilt. 2: the document title is part of ``text_norm``. Also bump it when the
# Word or PDF text extraction changes: it is not visible in the Markdown hashes.
CHUNKING_VERSION = 2
CHUNKS_PER_EMBED_CALL = 16
_SKIPPED_STEMS = {"readme"}
_SKIPPED_PREFIXES = ("_", "~$")  # "~$" is the lock file Word leaves next to an open document


class KnowledgeIngestError(DomainError):
    """One or more files are invalid; the message lists every problem with its file."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("knowledge_invalid", "\n".join(problems))


@dataclass(frozen=True, slots=True)
class IngestReport:
    created: tuple[str, ...]
    updated: tuple[str, ...]
    unchanged: tuple[str, ...]
    removed: tuple[str, ...]


def ingest_knowledge(session: Session, directory: Path, *, clock: Clock) -> IngestReport:
    """Make the database match ``directory``: add, update, skip unchanged, remove deleted."""
    if not directory.is_dir():
        raise DomainError("knowledge_dir_missing", f"knowledge directory not found: {directory}")
    parsed = _parse_all(directory)
    _check_references(session, parsed)
    existing = {row.code: row for row in session.scalars(select(Document))}

    created: list[str] = []
    updated: list[str] = []
    unchanged: list[str] = []
    for document in parsed:
        code = document.meta.code
        digest = content_hash(document)
        row = existing.get(code)
        if row is None:
            created.append(code)
            _store(session, document, digest, clock, None)
        elif row.content_hash != digest:
            updated.append(code)
            _store(session, document, digest, clock, row)
        else:
            unchanged.append(code)
    removed = sorted(existing.keys() - {d.meta.code for d in parsed})
    for code in removed:
        _remove(session, existing[code])
    session.flush()
    return IngestReport(tuple(created), tuple(updated), tuple(unchanged), tuple(removed))


def embed_chunks(session: Session, embedder: Embedder) -> int:
    """Embed every chunk without a vector from ``embedder`` (none, or another model's); returns
    how many were embedded. Run it after ``ingest_knowledge``: changed documents get new chunks
    with no vector, unchanged ones are left alone. Same transaction rules as the ingest."""
    stale = list(
        session.execute(
            select(DocumentChunk, Document.title)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                or_(
                    DocumentChunk.embedding.is_(None),
                    DocumentChunk.embedding_model.is_distinct_from(embedder.name),
                )
            )
            .order_by(Document.code, DocumentChunk.ord)
        )
    )
    for start in range(0, len(stale), CHUNKS_PER_EMBED_CALL):
        batch = stale[start : start + CHUNKS_PER_EMBED_CALL]
        vectors = embedder.embed_passages(
            [passage_text(title, chunk.heading_path, chunk.text) for chunk, title in batch]
        )
        if len(vectors) != len(batch):
            raise DomainError("embedding_mismatch", "the embedder returned a wrong vector count")
        for (chunk, _), vector in zip(batch, vectors, strict=True):
            chunk.embedding = vector
            chunk.embedding_model = embedder.name
    session.flush()
    return len(stale)


def content_hash(document: ParsedDocument) -> str:
    """Covers metadata and ACL as well as text: a changed audience must trigger a re-ingest."""
    canonical: dict[str, object] = {
        "chunking_version": CHUNKING_VERSION,
        "source_path": document.source_path,
        "meta": document.meta.model_dump(mode="json"),
        "chunks": [[c.ord, c.heading_path, c.text] for c in document.chunks],
    }
    if document.source_sha256 is not None:
        canonical["source_sha256"] = document.source_sha256
    payload = json.dumps(canonical, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def source_files(directory: Path) -> Iterator[Path]:
    """The Markdown files."""
    yield from _files_with_suffixes(directory, (".md",))


def binary_source_files(directory: Path) -> Iterator[Path]:
    """The Word and PDF files."""
    yield from _files_with_suffixes(directory, BINARY_SUFFIXES)


def has_knowledge_sources(directory: Path) -> bool:
    return any(source_files(directory)) or any(binary_source_files(directory))


def _files_with_suffixes(directory: Path, suffixes: tuple[str, ...]) -> Iterator[Path]:
    for path in sorted(directory.rglob("*")):
        if path.suffix.lower() not in suffixes or not path.is_file():
            continue
        if path.name.startswith(_SKIPPED_PREFIXES) or path.stem.lower() in _SKIPPED_STEMS:
            continue
        yield path


def _parse_all(directory: Path) -> list[ParsedDocument]:
    catalog = read_catalog(directory)
    problems = list(catalog.problems)
    parsed = _parse_markdown_files(directory, problems)
    parsed += _parse_binary_files(directory, catalog, problems)
    problems += _duplicate_codes(parsed)
    if problems:
        raise KnowledgeIngestError(problems)
    return sorted(parsed, key=lambda d: d.meta.code)


def _parse_markdown_files(directory: Path, problems: list[str]) -> list[ParsedDocument]:
    parsed: list[ParsedDocument] = []
    for path in source_files(directory):
        relative = path.relative_to(directory).as_posix()
        try:
            parsed.append(parse_markdown(relative, path.read_text(encoding="utf-8")))
        except UnicodeDecodeError:
            problems.append(f"{relative}: the file is not valid UTF-8")
        except KnowledgeFormatError as error:
            problems.append(str(error))
    return parsed


def _parse_binary_files(
    directory: Path, catalog: Catalog, problems: list[str]
) -> list[ParsedDocument]:
    parsed: list[ParsedDocument] = []
    found: set[str] = set()
    for path in binary_source_files(directory):
        relative = path.relative_to(directory).as_posix()
        found.add(relative)
        meta = catalog.entries.get(relative)
        if meta is None:
            if relative not in catalog.listed_paths:
                problems.append(f"{relative}: no entry in {CATALOG_FILE}")
            continue
        try:
            parsed.append(parse_binary_document(relative, path.read_bytes(), meta))
        except KnowledgeFormatError as error:
            problems.append(str(error))
    for listed in sorted(catalog.listed_paths - found):
        problems.append(f"{CATALOG_FILE}:{listed}: {_why_not_a_source(directory, listed)}")
    return parsed


def _why_not_a_source(directory: Path, listed: str) -> str:
    if not listed.lower().endswith(BINARY_SUFFIXES):
        return "only .docx and .pdf files belong in the catalog (Markdown has a front matter)"
    if not (directory / listed).is_file():
        return "no such file"
    return "the file is not read (its name starts with '_' or '~$', or is a README)"


def _duplicate_codes(parsed: list[ParsedDocument]) -> list[str]:
    first_file_of: dict[str, str] = {}
    problems: list[str] = []
    for document in sorted(parsed, key=lambda d: d.source_path):
        code = document.meta.code
        if code in first_file_of:
            problems.append(
                f"{document.source_path}: code {code} is already used by {first_file_of[code]}"
            )
        else:
            first_file_of[code] = document.source_path
    return problems


def _check_references(session: Session, documents: list[ParsedDocument]) -> None:
    """A typo in an audience would silently lock everybody out; a typo in an owner hides it."""
    departments = set(session.scalars(select(Department.code)))
    employees = set(session.scalars(select(Employee.code)))
    problems: list[str] = []
    for document in documents:
        for principal in document.meta.principals:
            if principal.principal_type == "department" and principal.value not in departments:
                problems.append(
                    f"{document.source_path}: audience department {principal.value} does not exist"
                )
        owner = document.meta.owner
        if owner is not None and owner not in employees:
            problems.append(f"{document.source_path}: owner {owner} is not an employee code")
    if problems:
        raise KnowledgeIngestError(problems)


def _store(
    session: Session,
    document: ParsedDocument,
    digest: str,
    clock: Clock,
    row: Document | None,
) -> None:
    meta = document.meta
    owner_id = (
        session.scalar(select(Employee.id).where(Employee.code == meta.owner))
        if meta.owner
        else None
    )
    if row is None:
        row = Document(code=meta.code)
        session.add(row)
    else:
        _clear_children(session, row.id)
    row.title = meta.title
    row.kind = meta.kind
    row.visibility = meta.visibility
    row.owner_employee_id = owner_id
    row.version = meta.version
    row.effective_date = meta.effective_date
    row.source_path = document.source_path
    row.source_format = document.source_format
    row.source_note = meta.source_note
    row.content_hash = digest
    row.ingested_at = clock.now()
    session.flush()
    session.add_all(
        DocumentAcl(
            document_id=row.id,
            principal_type=principal.principal_type,
            principal_value=principal.value,
        )
        for principal in meta.principals
    )
    session.add_all(
        DocumentChunk(
            document_id=row.id,
            ord=chunk.ord,
            heading_path=chunk.heading_path,
            text=chunk.text,
            text_norm=search_text(meta.title, chunk.heading_path, chunk.text),
        )
        for chunk in document.chunks
    )


def _clear_children(session: Session, document_id: int) -> None:
    session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
    session.execute(delete(DocumentAcl).where(DocumentAcl.document_id == document_id))
    session.flush()


def _remove(session: Session, row: Document) -> None:
    _clear_children(session, row.id)
    session.delete(row)
