"""Reads one Markdown knowledge file: YAML front matter plus a body cut into chunks (FR-DOC-02)."""

from dataclasses import dataclass
from datetime import date
from typing import Self

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictStr,
    ValidationError,
    model_validator,
)

from helpdesk.core.errors import DomainError
from helpdesk.models.enums import (
    DocumentKind,
    EmployeeRole,
    PrincipalType,
    SourceFormat,
    Visibility,
)
from helpdesk.services.knowledge.chunking import Chunk, chunk_body
from helpdesk.services.knowledge.text_clean import strip_fake_delimiters

_FRONT_MATTER_DELIMITER = "---"
_CODE_PATTERN = r"[A-Z]{2,4}-\d{3}"


class KnowledgeFormatError(DomainError):
    """A knowledge file that cannot be ingested; the message always names the file."""

    def __init__(self, source_path: str, detail: str) -> None:
        super().__init__("knowledge_invalid", f"{source_path}: {detail}")


@dataclass(frozen=True, slots=True)
class Principal:
    principal_type: PrincipalType
    value: str


class _AudienceRule(BaseModel):
    """One ACL entry: exactly one of ``department`` or ``role``."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    department: str | None = Field(default=None, min_length=1)
    role: EmployeeRole | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.department is None) == (self.role is None):
            raise ValueError("an audience entry needs exactly one of 'department' or 'role'")
        return self


class DocumentMeta(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    code: str = Field(pattern=_CODE_PATTERN)
    title: StrictStr = Field(min_length=1)
    kind: DocumentKind
    visibility: Visibility
    audience: tuple[_AudienceRule, ...] = ()
    owner: str | None = None
    version: StrictStr = Field(min_length=1)  # strict: an unquoted 1.0 would become a float
    effective_date: date
    source_note: str | None = None

    @model_validator(mode="after")
    def _audience_matches_visibility(self) -> Self:
        restricted = self.visibility == Visibility.RESTRICTED
        if restricted and not self.audience:
            raise ValueError("audience is required for a restricted document (fail-closed)")
        if not restricted and self.audience:
            raise ValueError("audience is only allowed on a restricted document")
        return self

    @property
    def principals(self) -> tuple[Principal, ...]:
        return tuple(
            Principal(PrincipalType.DEPARTMENT, rule.department)
            if rule.department is not None
            else Principal(PrincipalType.ROLE, str(rule.role))
            for rule in self.audience
        )


@dataclass(frozen=True, slots=True)
class ParsedDocument:
    meta: DocumentMeta
    chunks: tuple[Chunk, ...]
    source_path: str
    source_format: SourceFormat = SourceFormat.MD
    # Hash of the file bytes; only formats whose text is derived from binary data carry one.
    source_sha256: str | None = None


def parse_markdown(source_path: str, raw: str) -> ParsedDocument:
    """``source_path`` is relative to the knowledge directory and only used in messages."""
    text = strip_fake_delimiters(raw.removeprefix("﻿")).replace("\r\n", "\n")
    front, body = _split_front_matter(source_path, text)
    meta = _read_meta(source_path, front)
    chunks = chunk_body(body, fallback_heading=meta.title)
    if not chunks:
        raise KnowledgeFormatError(source_path, "the document has no content")
    return ParsedDocument(meta, chunks, source_path)


def _split_front_matter(source_path: str, text: str) -> tuple[str, str]:
    lines = text.split("\n")
    if lines[0].strip() != _FRONT_MATTER_DELIMITER:
        raise KnowledgeFormatError(source_path, "the file must start with a YAML front matter")
    for index in range(1, len(lines)):
        if lines[index].strip() == _FRONT_MATTER_DELIMITER:
            return "\n".join(lines[1:index]), "\n".join(lines[index + 1 :])
    raise KnowledgeFormatError(source_path, "the YAML front matter is not closed with '---'")


def _read_meta(source_path: str, front: str) -> DocumentMeta:
    try:
        data = yaml.safe_load(front)
    except yaml.YAMLError as error:
        raise KnowledgeFormatError(source_path, f"invalid YAML front matter: {error}") from error
    if not isinstance(data, dict):
        raise KnowledgeFormatError(source_path, "the front matter must be a YAML mapping")
    return validate_meta(source_path, data, where="front matter")


def validate_meta(source_path: str, data: object, *, where: str) -> DocumentMeta:
    """``where`` names the place the metadata came from, for the message."""
    try:
        return DocumentMeta.model_validate(data)
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in e['loc']) or where}: {e['msg']}"
            for e in error.errors()
        )
        raise KnowledgeFormatError(source_path, problems) from error
