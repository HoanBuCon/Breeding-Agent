"""Spotlighting of untrusted text (AGENT_AND_POLICY section 9, ADR-017 item 9).

Anything the model reads that did not come from the system prompt is wrapped as data. The marker
strings are removed from the text first, so no source can close the block early or fake a system
event. Used for tool results, documents, ticket text and event payloads.
"""

import re
import unicodedata

DATA_OPEN = "<<DỮ_LIỆU"
DATA_CLOSE = "<</DỮ_LIỆU>>"
EVENT_OPEN = "<<SỰ_KIỆN_HỆ_THỐNG"
EVENT_CLOSE = "<</SỰ_KIỆN_HỆ_THỐNG>>"

# Zero-width and formatting characters would let a marker survive a plain substring search.
_INVISIBLE = re.compile(r"[​-‏⁠-⁤﻿­]")
_MARKER = re.compile(
    r"<{2,}\s*/?\s*(?:DỮ[_\s]*LIỆU|SỰ[_\s]*KIỆN[_\s]*HỆ[_\s]*THỐNG)", re.IGNORECASE
)
_SOURCE_UNSAFE = re.compile(r"[^A-Za-z0-9_.:\-]")


def strip_markers(text: str) -> str:
    """The text without any spotlight marker. Normalised (NFKC) first so that full-width or
    composed look-alikes of the marker characters are caught too."""
    normalised = unicodedata.normalize("NFKC", _INVISIBLE.sub("", text))
    # Removing a marker can join the text around it into a new one ("<<DỮ_<<DỮ_LIỆULIỆU").
    while (stripped := _MARKER.sub("", normalised)) != normalised:
        normalised = stripped
    return stripped


def wrap_untrusted(source: str, text: str) -> str:
    """``source`` names where the text came from, for example ``tool:create_ticket``."""
    label = _SOURCE_UNSAFE.sub("_", source)[:64]
    return f"{DATA_OPEN} nguồn={label}>>\n{strip_markers(text)}\n{DATA_CLOSE}"


def system_event(kind: str, text: str) -> str:
    """A server-written event for the model. The body is still stripped: it may quote ticket or
    approval text typed by people."""
    label = _SOURCE_UNSAFE.sub("_", kind)[:64]
    return f"{EVENT_OPEN} loại={label}>>\n{strip_markers(text)}\n{EVENT_CLOSE}"
