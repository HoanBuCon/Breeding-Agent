"""Declarative base of the Agent 67 tables: its own metadata, so no key can cross to Core."""

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

from helpdesk.core.model_base import NAMING_CONVENTION, TYPE_ANNOTATION_MAP


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = TYPE_ANNOTATION_MAP
