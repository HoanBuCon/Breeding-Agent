from pathlib import Path

import pytest

from helpdesk.services.knowledge.catalog import CATALOG_FILE, read_catalog

ENTRY = """\
  policies/a.docx:
    code: CS-050
    title: Quy chế A
    kind: policy
    visibility: internal
    version: "1.0"
    effective_date: 2026-01-01
"""


def write_catalog(directory: Path, text: str) -> None:
    (directory / CATALOG_FILE).write_text(text, encoding="utf-8")


def test_an_absent_or_empty_catalog_is_valid(tmp_path: Path) -> None:
    assert read_catalog(tmp_path).problems == []
    for text in ("", "documents:\n", "documents: {}\n"):
        write_catalog(tmp_path, text)
        catalog = read_catalog(tmp_path)
        assert (catalog.entries, catalog.problems) == ({}, [])


def test_an_entry_is_read_with_the_same_fields_as_a_front_matter(tmp_path: Path) -> None:
    write_catalog(tmp_path, "documents:\n" + ENTRY)

    catalog = read_catalog(tmp_path)

    assert catalog.problems == []
    meta = catalog.entries["policies/a.docx"]
    assert (meta.code, meta.title, meta.version) == ("CS-050", "Quy chế A", "1.0")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (":\n  - [", "invalid YAML"),
        ("- a\n", "only top-level key"),
        ("docs:\n  x: 1\n", "only top-level key"),
        ("documents: [a]\n", "must map file paths"),
        ("documents:\n  1: {}\n", "must be a string"),
        ("documents:\n  a.docx: not-a-mapping\n", "_catalog.yaml:a.docx"),
    ],
)
def test_a_malformed_catalog_reports_the_problem(tmp_path: Path, text: str, expected: str) -> None:
    write_catalog(tmp_path, text)

    problems = read_catalog(tmp_path).problems

    assert len(problems) == 1
    assert expected in problems[0]


def test_every_invalid_entry_is_reported_and_stays_listed(tmp_path: Path) -> None:
    write_catalog(
        tmp_path,
        "documents:\n"
        + ENTRY
        + ENTRY.replace("a.docx", "b.docx").replace("internal", "restricted")
        + ENTRY.replace("a.docx", "c.docx")
        + "    colour: red\n",
    )

    catalog = read_catalog(tmp_path)

    assert set(catalog.entries) == {"policies/a.docx"}
    assert catalog.listed_paths == {"policies/a.docx", "policies/b.docx", "policies/c.docx"}
    assert len(catalog.problems) == 2
    assert "audience is required" in catalog.problems[0]
    assert "colour" in catalog.problems[1]


def test_a_catalog_that_is_not_utf8_is_reported(tmp_path: Path) -> None:
    (tmp_path / CATALOG_FILE).write_bytes(b"\xff\xfe\x00")

    assert "not valid UTF-8" in read_catalog(tmp_path).problems[0]
