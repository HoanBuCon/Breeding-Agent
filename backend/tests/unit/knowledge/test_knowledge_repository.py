"""The real knowledge/ directory of the repository must stay loadable."""

from pathlib import Path

import pytest

from helpdesk.services.knowledge.ingest import source_files
from helpdesk.services.knowledge.markdown import parse_markdown

KNOWLEDGE = Path(__file__).resolve().parents[4] / "knowledge"
FILES = list(source_files(KNOWLEDGE)) if KNOWLEDGE.is_dir() else []

pytestmark = pytest.mark.skipif(not FILES, reason="knowledge/ has no documents")


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_each_real_document_parses(path: Path) -> None:
    parsed = parse_markdown(path.relative_to(KNOWLEDGE).as_posix(), path.read_text("utf-8"))

    assert parsed.chunks
    assert parsed.meta.code in path.name


def test_codes_are_unique_and_restricted_documents_have_an_audience() -> None:
    documents = [parse_markdown(p.name, p.read_text("utf-8")) for p in FILES]

    codes = [d.meta.code for d in documents]
    assert len(codes) == len(set(codes))
    assert all(d.meta.principals for d in documents if d.meta.visibility == "restricted")
