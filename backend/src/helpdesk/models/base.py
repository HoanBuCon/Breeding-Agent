"""Declarative base, naming convention and column helpers shared by all models."""

from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    MetaData,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {  # noqa: RUF012 - SQLAlchemy declarative hook
        str: Text(),
        bool: Boolean(),
        datetime: DateTime(timezone=True),
        date: Date(),
        dict[str, Any]: JSONB(),
        list[Any]: JSONB(),
    }


class IdMixin:
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)


def fk(target: str, *, nullable: bool = False, **kwargs: Any) -> Mapped[Any]:
    """BIGINT foreign key column."""
    return mapped_column(BigInteger, ForeignKey(target, **kwargs), nullable=nullable)


# Keys of ``info`` on the constraints ``one_of`` makes, for code that reads the models.
ONE_OF_COLUMN = "one_of_column"
ONE_OF_ENUM = "one_of_enum"


def one_of(column: str, enum: type[StrEnum], *, label: str | None = None) -> CheckConstraint:
    """CHECK (column IN (...enum values...)); NULL passes, so pair with NOT NULL where needed."""
    values = ", ".join(f"'{member.value}'" for member in enum)
    return CheckConstraint(
        f"{column} IN ({values})",
        name=label or f"{column}_valid",
        info={ONE_OF_COLUMN: column, ONE_OF_ENUM: enum},
    )


def false_default() -> Any:
    return text("false")


def zero_default() -> Any:
    return text("0")


def empty_json_object() -> Any:
    return text("'{}'::jsonb")


def empty_json_array() -> Any:
    return text("'[]'::jsonb")
