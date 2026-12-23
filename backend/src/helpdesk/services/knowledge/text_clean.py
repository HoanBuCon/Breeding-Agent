"""Removes from the text of a document what must not reach the index: forged data wrappers and,
for text pulled out of Word or PDF, control characters and line breaks."""

import re
import unicodedata

_CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
# NFC first: a decomposed "Ữ" must not slip past the pattern. Only the delimiters the system
# itself uses to wrap untrusted data are removed (AGENT_AND_POLICY section 8).
_FAKE_DELIMITER = re.compile(r"<<\s*/?\s*(?:DỮ_LIỆU|SỰ_KIỆN_HỆ_THỐNG)[^>\n]*(?:>>)?", re.IGNORECASE)


def strip_fake_delimiters(text: str) -> str:
    """Remove forged data/event wrappers so a document cannot pose as system content."""
    text = unicodedata.normalize("NFC", text)
    # Removing a wrapper can join the text around it into a new one.
    while (stripped := _FAKE_DELIMITER.sub("", text)) != text:
        text = stripped
    return stripped


def clean_line(text: str) -> str:
    """NFC, no forged data wrappers (AGENT_AND_POLICY section 8), no control characters, one
    line with single spaces."""
    text = _CONTROL_CHARACTERS.sub(" ", unicodedata.normalize("NFC", text))
    return " ".join(strip_fake_delimiters(text).split())
