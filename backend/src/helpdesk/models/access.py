"""Access control: groups, memberships, resources (ERD 2.2)."""

from datetime import datetime

from sqlalchemy import Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from helpdesk.core.model_base import IdMixin, fk, one_of
from helpdesk.models.base import Base
from helpdesk.models.enums import GrantedVia, GroupKind, ResourceType, Sensitivity


class Group(IdMixin, Base):
    __tablename__ = "groups"
    __table_args__ = (one_of("kind", GroupKind),)

    code: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    kind: Mapped[str]
    department_id: Mapped[int | None] = fk("departments.id", nullable=True)


class GroupMembership(IdMixin, Base):
    __tablename__ = "group_memberships"
    __table_args__ = (
        one_of("granted_via", GrantedVia),
        UniqueConstraint("group_id", "account_id", name="uq_group_memberships_group_account"),
        Index("ix_group_memberships_account", "account_id"),
    )

    group_id: Mapped[int] = fk("groups.id")
    account_id: Mapped[int] = fk("accounts.id")
    granted_at: Mapped[datetime]
    granted_via: Mapped[str]
    source_ticket_id: Mapped[int | None] = fk("tickets.id", nullable=True)
    expires_at: Mapped[datetime | None]


class Resource(IdMixin, Base):
    __tablename__ = "resources"
    __table_args__ = (one_of("type", ResourceType), one_of("sensitivity", Sensitivity))

    code: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    description: Mapped[str]
    type: Mapped[str]
    # NULL = company-wide resource (ERD 2.2)
    department_id: Mapped[int | None] = fk("departments.id", nullable=True)
    owner_employee_id: Mapped[int] = fk("employees.id")
    sensitivity: Mapped[str]
    access_group_id: Mapped[int] = fk("groups.id")
