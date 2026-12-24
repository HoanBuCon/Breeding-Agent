"""Vietnamese text normalisation shared by ingestion and every search (ADR-012)."""

import re
import unicodedata

_COMBINING_MARK = "Mn"
_WORD = re.compile(r"[a-z0-9]+")


def normalize(text: str) -> str:
    """NFC, lower case, no diacritics, 'đ' written as 'd'."""
    lowered = unicodedata.normalize("NFC", text).lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", lowered)
    return "".join(c for c in decomposed if unicodedata.category(c) != _COMBINING_MARK)


def tokenize(text: str) -> list[str]:
    return _WORD.findall(normalize(text))
