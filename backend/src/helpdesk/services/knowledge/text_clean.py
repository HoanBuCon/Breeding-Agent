"""Turns text pulled out of Word or PDF into a single clean line."""

import re
import unicodedata

from helpdesk.services.knowledge.normalize import strip_fake_delimiters

_CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_line(text: str) -> str:
    """NFC, no forged data wrappers (AGENT_AND_POLICY section 8), no control characters, one
    line with single spaces."""
    text = _CONTROL_CHARACTERS.sub(" ", unicodedata.normalize("NFC", text))
    return " ".join(strip_fake_delimiters(text).split())
