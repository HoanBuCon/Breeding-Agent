"""Mechanical part of the code standard in CLAUDE.md."""

import re
import tokenize
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
SOURCES = sorted(
    path
    for folder in (BACKEND / "src", BACKEND / "tests", BACKEND.parent / "scripts")
    for path in folder.rglob("*.py")
)
DIVIDER = re.compile(r"[-=*~#_]{3,}")
OPEN_WORK = re.compile(r"\b(TODO|FIXME|XXX|HACK)\b")
WORK_HISTORY = re.compile(r"^#\s*\(\d+\)|\breview fix\b", re.IGNORECASE)
DECORATIVE_RANGES = (
    (0x2190, 0x21FF),  # arrows
    (0x2500, 0x27BF),  # box drawing, shapes, dingbats
    (0x2B00, 0x2BFF),
    (0x1F000, 0x1FAFF),  # emoji
)


def _is_decorative(text: str) -> bool:
    return any(low <= ord(char) <= high for char in text for low, high in DECORATIVE_RANGES)


def _comments(path: Path) -> list[tuple[int, str]]:
    with path.open("rb") as source:
        tokens = list(tokenize.tokenize(source.readline))
    return [(t.start[0], t.string) for t in tokens if t.type == tokenize.COMMENT]


def test_comments_are_clean() -> None:
    problems = []
    for path in SOURCES:
        name = path.relative_to(BACKEND.parent).as_posix()
        problems += [
            f"{name}:{line}: {comment}"
            for line, comment in _comments(path)
            if DIVIDER.search(comment) or OPEN_WORK.search(comment) or WORK_HISTORY.search(comment)
        ]
        problems += [
            f"{name}:{number}: decorative character"
            for number, text in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
            if _is_decorative(text)
        ]
    assert not problems, "\n".join(problems)
