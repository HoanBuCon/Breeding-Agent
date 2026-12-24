"""Software/hardware catalogue, catalogue requests and joiner-mover-leaver (ERD 2.3)."""

from datetime import date, datetime

from sqlalchemy import Index, text
from sqlalchemy.orm import Mapped, mapped_column

from helpdesk.core.model_base import IdMixin, fk, one_of
from helpdesk.models.base import Base
from helpdesk.models.enums import (
    CatalogKind,
    CatalogPolicy,
    CatalogRequestStatus,
    JmlKind,
    JmlStatus,
)


class CatalogItem(IdMixin, Base):
    __tablename__ = "catalog_items"
    __table_args__ = (one_of("kind", CatalogKind), one_of("policy", CatalogPolicy))

    code: Mapped[str] = mapped_column(unique=True)
    kind: Mapped[str]
    name: Mapped[str]
    vendor: Mapped[str]
    aliases: Mapped[str] = mapped_column(server_default=text("''"))
    policy: Mapped[str]
    policy_note: Mapped[str] = mapped_column(server_default=text("''"))
    subcategory: Mapped[str]
    # BR-10 counts per limit group, not per item
    limit_group: Mapped[str | None]
    owner_employee_id: Mapped[int | None] = fk("employees.id", nullable=True)


class CatalogRequest(IdMixin, Base):
    __tablename__ = "catalog_requests"
    __table_args__ = (
        one_of("status", CatalogRequestStatus),
        Index("ix_catalog_requests_employee_item_status", "employee_id", "item_id", "status"),
    )

    employee_id: Mapped[int] = fk("employees.id")
    item_id: Mapped[int] = fk("catalog_items.id")
    justification: Mapped[str]
    status: Mapped[str]
    ticket_id: Mapped[int] = fk("tickets.id")
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]


class JmlRequest(IdMixin, Base):
    __tablename__ = "jml_requests"
    __table_args__ = (one_of("kind", JmlKind), one_of("status", JmlStatus))

    kind: Mapped[str]
    subject_employee_id: Mapped[int] = fk("employees.id")
    requested_by_id: Mapped[int] = fk("employees.id")
    target_department_id: Mapped[int | None] = fk("departments.id", nullable=True)
    effective_date: Mapped[date]
    status: Mapped[str]
    ticket_id: Mapped[int] = fk("tickets.id")
