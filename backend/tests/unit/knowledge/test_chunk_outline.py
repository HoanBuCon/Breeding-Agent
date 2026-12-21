from golden_sample import SAMPLE

from helpdesk.services.knowledge.chunking import (
    MAX_CHUNK_CHARS,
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


def test_text_before_the_first_heading_uses_the_fallback_and_levels_nest() -> None:
    chunks = chunk_outline(
        [
            BlockElement("Đầu."),
            HeadingElement(0, "Tiêu đề"),
            HeadingElement(1, "A"),
            BlockElement("Một."),
            HeadingElement(2, "B"),
            BlockElement("Hai."),
            HeadingElement(1, "C"),
            BlockElement("Ba."),
        ],
        fallback_heading="Gốc",
    )

    assert [(c.ord, c.heading_path, c.text) for c in chunks] == [
        (1, "Gốc", "Đầu."),
        (2, "Tiêu đề > A", "Một."),
        (3, "Tiêu đề > A > B", "Hai."),
        (4, "Tiêu đề > C", "Ba."),
    ]


def test_a_block_that_looks_like_markdown_is_kept_as_text() -> None:
    chunks = chunk_outline(
        [BlockElement("# not a heading"), BlockElement("```"), BlockElement("tiếp")],
        fallback_heading="T",
    )

    assert [c.heading_path for c in chunks] == ["T"]
    assert chunks[0].text == "# not a heading\n\n```\n\ntiếp"


def test_a_long_section_is_split_by_paragraph_within_the_size_limit() -> None:
    blocks = [BlockElement("x" * 500) for _ in range(5)]

    chunks = chunk_outline(blocks, fallback_heading="T")

    assert len(chunks) == 3
    assert all(len(c.text) <= MAX_CHUNK_CHARS for c in chunks)


def test_an_outline_without_blocks_has_no_chunks() -> None:
    assert chunk_outline([HeadingElement(1, "Trống")], fallback_heading="T") == ()
