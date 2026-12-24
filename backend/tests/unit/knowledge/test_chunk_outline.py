from golden_sample import SAMPLE

from helpdesk.services.knowledge.chunking import (
    BlockElement,
    HeadingElement,
    chunk_body,
    chunk_outline,
)
from helpdesk.services.knowledge.ingest import content_hash
from helpdesk.services.knowledge.markdown import parse_markdown

# Computed with the Markdown chunking code before the outline path was added.
GOLDEN_MARKDOWN_HASH = "98688d06b2f9ee770aab9ea115f5ff9658896318852af1d263b40323219d735e"


def test_markdown_chunks_and_content_hash_are_the_same_as_before_office_formats() -> None:
    document = parse_markdown("kb/x.md", SAMPLE)

    assert len(document.chunks) == 6
    assert content_hash(document) == GOLDEN_MARKDOWN_HASH


def test_an_outline_gives_the_chunks_the_equivalent_markdown_gives() -> None:
    long_paragraphs = [BlockElement(f"Đoạn {i}: " + " ".join(["chữ"] * 90)) for i in range(5)]
    body = "Mở đầu.\n\n# Chính\n\nCác bước:\n\n1. Một\n\n2. Hai\n\n## Con\n\n" + "\n\n".join(
        block.text for block in long_paragraphs
    )
    elements = [
        BlockElement("Mở đầu."),
        HeadingElement(1, "Chính"),
        BlockElement("Các bước:"),
        BlockElement("1. Một"),
        BlockElement("2. Hai"),
        HeadingElement(2, "Con"),
        *long_paragraphs,
    ]

    assert chunk_outline(elements, fallback_heading="T") == chunk_body(body, fallback_heading="T")


def test_a_block_that_looks_like_markdown_is_kept_as_text() -> None:
    chunks = chunk_outline(
        [BlockElement("# not a heading"), BlockElement("```"), BlockElement("tiếp")],
        fallback_heading="T",
    )

    assert [c.heading_path for c in chunks] == ["T"]
    assert chunks[0].text == "# not a heading\n\n```\n\ntiếp"
