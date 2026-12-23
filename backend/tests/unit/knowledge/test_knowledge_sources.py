from pathlib import Path

from helpdesk.services.knowledge.ingest import has_knowledge_sources


def test_a_directory_with_only_a_word_or_pdf_file_has_sources(tmp_path: Path) -> None:
    assert not has_knowledge_sources(tmp_path)
    (tmp_path / "_catalog.yaml").write_text("", encoding="utf-8")
    assert not has_knowledge_sources(tmp_path)
    (tmp_path / "a.PDF").write_bytes(b"x")
    assert has_knowledge_sources(tmp_path)
