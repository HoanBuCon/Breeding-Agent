"""Splits a document body into chunks along headings (FR-DOC-02)."""

import re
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
        level = len(heading.group(1))
        while outline and outline[-1][0] >= level:
            outline.pop()
        outline.append((level, heading.group(2)))
        sections.append(_Section([title for _, title in outline], []))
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
    units: list[str] = []
    for block in _blocks(lines):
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
