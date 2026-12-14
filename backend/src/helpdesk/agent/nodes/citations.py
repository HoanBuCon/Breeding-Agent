"""Citations in answers and the passage codes a conversation may cite (BR-20).

A citation is ``[CODE#n]`` where ``CODE#n`` names one passage: document code, then passage
number. One pair of brackets may hold several, separated by commas or semicolons.
"""

import re
from typing import Any

from helpdesk.agent.gateway import CONSULT_DOCUMENTS

UNVERIFIED_SOURCE_NOTE = "Lưu ý: chưa xác minh được nguồn của một số thông tin ở trên."

_BRACKET = re.compile(r"\s?\[([^\[\]\n]{1,200})\]")
_REF = re.compile(r"[A-Za-z0-9][\w.\-]*#\d+")
_SEPARATOR = re.compile(r"\s*[,;]\s*")


def _refs_in_bracket(inner: str) -> list[str] | None:
    """The refs of one bracket, or None when it is not a citation (any part is not a ref)."""
    parts = [part for part in _SEPARATOR.split(inner.strip()) if part]
    if parts and all(_REF.fullmatch(part) for part in parts):
        return parts
    return None


def cited_refs(text: str) -> list[str]:
    """Every distinct cited passage code, in order of first appearance."""
    found: list[str] = []
    for match in _BRACKET.finditer(text):
        refs = _refs_in_bracket(match.group(1)) or []
        found.extend(ref for ref in refs if ref not in found)
    return found


def invalid_refs(text: str, allowed: set[str]) -> list[str]:
    return [ref for ref in cited_refs(text) if ref not in allowed]


def strip_refs(text: str, invalid: set[str]) -> str:
    """The text without the given refs; a bracket left empty disappears with its space."""

    def keep_valid(match: re.Match[str]) -> str:
        refs = _refs_in_bracket(match.group(1))
        if refs is None:
            return match.group(0)
        remaining = [ref for ref in refs if ref not in invalid]
        if not remaining:
            return ""
        lead = " " if match.group(0).startswith(" ") else ""
        return f"{lead}[{', '.join(remaining)}]"

    return _BRACKET.sub(keep_valid, text)


def retrieved_refs(tool_name: str, content: dict[str, Any]) -> list[str]:
    """Passage codes a consult_documents result vouches for: every ``ref`` in
    ``data.retrieved`` and ``data.citations``."""
    if tool_name != CONSULT_DOCUMENTS:
        return []
    data = content.get("data")
    if not isinstance(data, dict):
        return []
    refs: list[str] = []
    for key in ("retrieved", "citations"):
        entries = data.get(key)
        for entry in entries if isinstance(entries, list) else []:
            ref = entry.get("ref") if isinstance(entry, dict) else None
            if isinstance(ref, str) and _REF.fullmatch(ref) and ref not in refs:
                refs.append(ref)
    return refs
