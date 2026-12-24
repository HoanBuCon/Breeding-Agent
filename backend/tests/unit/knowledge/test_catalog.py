from pathlib import Path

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


def test_an_entry_is_read_with_the_same_fields_as_a_front_matter(tmp_path: Path) -> None:
    write_catalog(tmp_path, "documents:\n" + ENTRY)

    catalog = read_catalog(tmp_path)

    assert catalog.problems == []
    meta = catalog.entries["policies/a.docx"]
    assert (meta.code, meta.title, meta.version) == ("CS-050", "Quy chế A", "1.0")


def test_a_malformed_catalog_reports_the_problem(tmp_path: Path) -> None:
    for text, expected in (
        (":\n  - [", "invalid YAML"),
        ("docs:\n  x: 1\n", "only top-level key"),
        ("documents:\n  a.docx: not-a-mapping\n", "_catalog.yaml:a.docx"),
    ):
        write_catalog(tmp_path, text)

        (problem,) = read_catalog(tmp_path).problems

        assert expected in problem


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
