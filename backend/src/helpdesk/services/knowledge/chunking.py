"""Splits a document body into chunks along headings (FR-DOC-02)."""

import re
from collections.abc import Iterable
from dataclasses import dataclass

MAX_CHUNK_CHARS = 1200
HEADING_SEPARATOR = " > "

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")
# A list item, numbered step or table row: units that belong together with their neighbours.
_STRUCTURED_START = re.compile(r"^\s*(?:[-*+]\s|\d+[.)]\s|\|)")
_PARAGRAPH_JOIN = "\n\n"


@dataclass(frozen=True, slots=True)
class Chunk:
    ord: int  # 1-based; the citation is "<document code>#<ord>"
    heading_path: str
    text: str


@dataclass(frozen=True, slots=True)
class HeadingElement:
    level: int  # 0 is allowed (a document title); a deeper heading has a larger level
    text: str


@dataclass(frozen=True, slots=True)
class BlockElement:
    """One paragraph, list item or table row, already free of line breaks."""

    text: str


Element = HeadingElement | BlockElement


@dataclass(slots=True)
class _Section:
    path: list[str]
    lines: list[str]


def chunk_body(body: str, *, fallback_heading: str) -> tuple[Chunk, ...]:
    """Chunks in document order. Text before the first heading gets ``fallback_heading``."""
    chunks: list[Chunk] = []
    for section in _sections(body, fallback_heading):
        path = HEADING_SEPARATOR.join(section.path)
        for text in _pack(_units(section.lines)):
            chunks.append(Chunk(len(chunks) + 1, path, text))
    return tuple(chunks)


def chunk_outline(elements: Iterable[Element], *, fallback_heading: str) -> tuple[Chunk, ...]:
    """Same chunks as ``chunk_body`` for formats that already know their headings (docx, pdf).

    Blocks never pass through the Markdown line scanner, so text that happens to look like a
    heading or a code fence in a Word or PDF paragraph is not misread."""
    chunks: list[Chunk] = []
    path = [fallback_heading]
    outline: list[tuple[int, str]] = []
    blocks: list[str] = []

    def flush() -> None:
        joined = HEADING_SEPARATOR.join(path)
        for text in _pack(_merge_blocks(blocks)):
            chunks.append(Chunk(len(chunks) + 1, joined, text))
        blocks.clear()

    for element in elements:
        if isinstance(element, BlockElement):
            blocks.append(element.text)
            continue
        flush()
        path = _enter_heading(outline, element.level, element.text)
    flush()
    return tuple(chunks)


def _enter_heading(outline: list[tuple[int, str]], level: int, title: str) -> list[str]:
    while outline and outline[-1][0] >= level:
        outline.pop()
    outline.append((level, title))
    return [text for _, text in outline]


def _sections(body: str, fallback_heading: str) -> list[_Section]:
    sections = [_Section([fallback_heading], [])]
    outline: list[tuple[int, str]] = []
    in_fence = False
    for line in body.splitlines():
        if _FENCE.match(line):
            in_fence = not in_fence
        heading = None if in_fence else _HEADING.match(line)
        if heading is None:
            sections[-1].lines.append(line)
            continue
        path = _enter_heading(outline, len(heading.group(1)), heading.group(2))
        sections.append(_Section(path, []))
    return sections


def _blocks(lines: list[str]) -> list[str]:
    """Paragraph-like blocks separated by blank lines; a code fence is never split."""
    blocks: list[list[str]] = [[]]
    in_fence = False
    for line in lines:
        if _FENCE.match(line):
            in_fence = not in_fence
        if not line.strip() and not in_fence:
            if blocks[-1]:
                blocks.append([])
            continue
        blocks[-1].append(line)
    return ["\n".join(block).rstrip() for block in blocks if block]


def _is_structured(block: str) -> bool:
    return bool(_STRUCTURED_START.match(block))


def _continues_previous(previous: str, block: str) -> bool:
    if previous.endswith(":"):
        return True
    if not _is_structured(previous):
        return False
    return _is_structured(block) or block[0] in " \t"


def _units(lines: list[str]) -> list[str]:
    """Blocks, with lists, tables and the sentence introducing them merged into one unit."""
    return _merge_blocks(_blocks(lines))


def _merge_blocks(blocks: list[str]) -> list[str]:
    units: list[str] = []
    for block in blocks:
        if units and _continues_previous(units[-1], block):
            units[-1] = f"{units[-1]}{_PARAGRAPH_JOIN}{block}"
        else:
            units.append(block)
    return units


def _pack(units: list[str]) -> list[str]:
    packed: list[str] = []
    current: list[str] = []
    size = 0
    for unit in units:
        parts = [unit] if len(unit) <= MAX_CHUNK_CHARS else _split_oversized(unit)
        for part in parts:
            if current and size + len(_PARAGRAPH_JOIN) + len(part) > MAX_CHUNK_CHARS:
                packed.append(_PARAGRAPH_JOIN.join(current))
                current, size = [], 0
            size += len(part) + (len(_PARAGRAPH_JOIN) if current else 0)
            current.append(part)
    if current:
        packed.append(_PARAGRAPH_JOIN.join(current))
    return packed


def _split_oversized(unit: str) -> list[str]:
    """Last resort for a list or table longer than a chunk: cut between lines."""
    parts: list[str] = []
    current: list[str] = []
    size = 0
    for line in unit.splitlines():
        if current and size + 1 + len(line) > MAX_CHUNK_CHARS:
            parts.append("\n".join(current))
            current, size = [], 0
        size += len(line) + (1 if current else 0)
        current.append(line)
    parts.append("\n".join(current))
    return parts
