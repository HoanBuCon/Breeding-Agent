"""``knowledge/_catalog.yaml``: the metadata of the Word and PDF files, which have no front matter.

One entry per file under ``documents``, keyed by the path relative to ``knowledge/``; the fields
are those of a Markdown front matter. A missing or empty catalog is valid.
"""

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from helpdesk.services.knowledge.markdown import (
    DocumentMeta,
    KnowledgeFormatError,
    validate_meta,
)

CATALOG_FILE = "_catalog.yaml"
_DOCUMENTS_KEY = "documents"


@dataclass(slots=True)
class Catalog:
    entries: dict[str, DocumentMeta] = field(default_factory=dict)
    listed_paths: set[str] = field(default_factory=set)  # includes the entries that are invalid
    problems: list[str] = field(default_factory=list)


def read_catalog(directory: Path) -> Catalog:
    path = directory / CATALOG_FILE
    if not path.is_file():
        return Catalog()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        return Catalog(problems=[f"{CATALOG_FILE}: the file is not valid UTF-8"])
    except yaml.YAMLError as error:
        return Catalog(problems=[f"{CATALOG_FILE}: invalid YAML: {error}"])
    if data is None:
        return Catalog()
    if not isinstance(data, dict) or set(data) != {_DOCUMENTS_KEY}:
        problem = f"{CATALOG_FILE}: the only top-level key must be '{_DOCUMENTS_KEY}'"
        return Catalog(problems=[problem])
    entries = data[_DOCUMENTS_KEY]
    if entries is None:
        return Catalog()
    if not isinstance(entries, dict):
        problem = f"{CATALOG_FILE}: '{_DOCUMENTS_KEY}' must map file paths to metadata"
        return Catalog(problems=[problem])
    return _validate_entries(entries)


def _validate_entries(entries: dict[object, object]) -> Catalog:
    catalog = Catalog()
    for key, value in entries.items():
        if not isinstance(key, str):
            catalog.problems.append(f"{CATALOG_FILE}: the file path {key!r} must be a string")
            continue
        catalog.listed_paths.add(key)
        try:
            catalog.entries[key] = validate_meta(f"{CATALOG_FILE}:{key}", value, where="entry")
        except KnowledgeFormatError as error:
            catalog.problems.append(str(error))
    return catalog
