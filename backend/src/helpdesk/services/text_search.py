"""How the search boxes of the portal compare text: case and Vietnamese marks are ignored, so
"may in" finds "Máy in". The text is never a pattern."""

import unicodedata
from typing import Any

from sqlalchemy import ColumnElement, and_, func, or_
from sqlalchemy.orm import InstrumentedAttribute

_TONES = ("", "\u0300", "\u0301", "\u0309", "\u0303", "\u0323")
_LETTERS = {"a": "aăâ", "e": "eê", "i": "i", "o": "oôơ", "u": "uư", "y": "y"}
_PLAIN = {"đ": "d"} | {
    marked: plain
    for plain, letters in _LETTERS.items()
    for letter in letters
    for tone in _TONES
    if (marked := unicodedata.normalize("NFC", letter + tone)) != plain
}
_MARKED_LETTERS, _PLAIN_LETTERS = "".join(_PLAIN), "".join(_PLAIN.values())
_TO_PLAIN = str.maketrans(_PLAIN)

type TextColumn = InstrumentedAttribute[str] | InstrumentedAttribute[str | None]


def fold(text: str) -> str:
    return unicodedata.normalize("NFC", text).lower().translate(_TO_PLAIN)


def _folded(column: TextColumn) -> ColumnElement[Any]:
    lowered = func.lower(func.normalize(column))
    return func.translate(lowered, _MARKED_LETTERS, _PLAIN_LETTERS)


def matches(text: str, *columns: TextColumn) -> ColumnElement[bool]:
    """Every word of ``text`` is part of at least one of the columns."""
    return and_(
        *(
            or_(*(_folded(column).contains(word, autoescape=True) for column in columns))
            for word in fold(text).split()
        )
    )


def excerpt(content: str, text: str, *, before: int = 30, length: int = 120) -> str:
    """The part of ``content`` around the first word of ``text`` it holds, on one line."""
    line = " ".join(unicodedata.normalize("NFC", content).split())
    places = [at for word in fold(text).split() if (at := fold(line).find(word)) >= 0]
    start = max(min(places, default=0) - before, 0)
    part = line[start : start + length]
    return f"{'…' if start else ''}{part}{'…' if start + length < len(line) else ''}"
