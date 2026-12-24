"""The real knowledge/ directory of the repository must stay loadable."""

from pathlib import Path

import pytest

from helpdesk.services.knowledge.ingest import source_files
from helpdesk.services.knowledge.markdown import parse_markdown

KNOWLEDGE = Path(__file__).resolve().parents[4] / "knowledge"
FILES = list(source_files(KNOWLEDGE)) if KNOWLEDGE.is_dir() else []

pytestmark = pytest.mark.skipif(not FILES, reason="knowledge/ has no documents")


def test_every_real_document_parses_with_a_unique_code_and_its_audience() -> None:
    documents = []
    for path in FILES:
        parsed = parse_markdown(path.relative_to(KNOWLEDGE).as_posix(), path.read_text("utf-8"))
        assert parsed.chunks and parsed.meta.code in path.name, path.name
        documents.append(parsed)

    codes = [d.meta.code for d in documents]
    assert len(codes) == len(set(codes))
    assert all(d.meta.principals for d in documents if d.meta.visibility == "restricted")
