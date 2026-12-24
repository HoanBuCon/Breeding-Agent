"""Internal documents with per-document visibility (ERD 2.5); RLS is in ``row_security``."""

from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from agent67.models.base import Base
from agent67.models.enums import DocumentKind, PrincipalType, SourceFormat, Visibility
from helpdesk.core.model_base import IdMixin, fk, one_of


class Document(IdMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (
        one_of("kind", DocumentKind),
        one_of("visibility", Visibility),
        one_of("source_format", SourceFormat),
    )

    code: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    kind: Mapped[str]
    visibility: Mapped[str]
    owner_code: Mapped[str | None]  # an employee of Core; checked when the file is loaded
    version: Mapped[str]
    effective_date: Mapped[date]
    source_path: Mapped[str]
    source_format: Mapped[str]
    source_note: Mapped[str | None]
    content_hash: Mapped[str]
    ingested_at: Mapped[datetime]


class DocumentAcl(IdMixin, Base):
    """Only meaningful for ``restricted`` documents; none rows = nobody may read (fail-closed)."""

    __tablename__ = "document_acl"
    __table_args__ = (
        one_of("principal_type", PrincipalType),
        UniqueConstraint(
            "document_id",
            "principal_type",
            "principal_value",
            name="uq_document_acl_document_principal",
        ),
        Index("ix_document_acl_principal", "principal_type", "principal_value"),
    )

    document_id: Mapped[int] = fk("documents.id")
    principal_type: Mapped[str]
    principal_value: Mapped[str]


class DocumentChunk(IdMixin, Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "ord", name="uq_document_chunks_document_ord"),
        Index("ix_document_chunks_document", "document_id"),
    )

    document_id: Mapped[int] = fk("documents.id")
    ord: Mapped[int]
    heading_path: Mapped[str]
    text: Mapped[str]
    text_norm: Mapped[str]
    # No fixed dimension (depends on the model) and no ANN index on purpose: exact scan under a
    # permission filter never silently drops results (ADR-015 item 4).
    embedding: Mapped[list[float] | None] = mapped_column(Vector(), nullable=True)
    embedding_model: Mapped[str | None]
