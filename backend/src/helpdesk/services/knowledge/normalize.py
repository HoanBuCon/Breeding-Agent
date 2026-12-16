"""Vietnamese text normalisation shared by ingestion and search (ADR-012)."""

import re
import unicodedata

_COMBINING_MARK = "Mn"
_WORD = re.compile(r"[a-z0-9]+")
# NFC first: a decomposed "Ữ" must not slip past the pattern. Only the delimiters the system
# itself uses to wrap untrusted data are removed (AGENT_AND_POLICY section 8).
_FAKE_DELIMITER = re.compile(r"<<\s*/?\s*(?:DỮ_LIỆU|SỰ_KIỆN_HỆ_THỐNG)[^>\n]*(?:>>)?", re.IGNORECASE)


def normalize(text: str) -> str:
    """NFC, lower case, no diacritics, 'đ' written as 'd'."""
    lowered = unicodedata.normalize("NFC", text).lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", lowered)
    return "".join(c for c in decomposed if unicodedata.category(c) != _COMBINING_MARK)


def tokenize(text: str) -> list[str]:
    return _WORD.findall(normalize(text))


def strip_fake_delimiters(text: str) -> str:
    """Remove forged data/event wrappers so a document cannot pose as system content."""
    text = unicodedata.normalize("NFC", text)
    # Removing a wrapper can join the text around it into a new one.
    while (stripped := _FAKE_DELIMITER.sub("", text)) != text:
        text = stripped
    return stripped
