"""The audit log as CSV for a spreadsheet (FR-AUD-03)."""

import csv
import io
import json
from collections.abc import Iterable
from typing import Any

from helpdesk.core.clock import local_iso

COLUMNS = (
    "ts",
    "actor_type",
    "actor_code",
    "actor_name",
    "channel",
    "action",
    "target_type",
    "target_ref",
    "outcome",
    "rule_ids",
    "policy_mode",
    "ticket_number",
    "conversation_public_id",
    "details",
)
# A spreadsheet runs a cell that starts with one of these as a formula (CSV injection).
_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")
_RULE_SEPARATOR = ";"
# Excel reads a file without this mark as the local code page and garbles Vietnamese.
UTF8_BOM = "\ufeff"


def safe_cell(value: str) -> str:
    """``value`` with a quote in front when a spreadsheet would take it for a formula."""
    return f"'{value}" if value.startswith(_FORMULA_STARTS) else value


def _cell(column: str, value: Any) -> str:
    if value is None:
        return ""
    if column == "ts":
        return local_iso(value)
    if column == "rule_ids":
        return safe_cell(_RULE_SEPARATOR.join(value))
    if column == "details":
        return safe_cell(json.dumps(value, ensure_ascii=False, sort_keys=True))
    return safe_cell(str(value))


def render(entries: Iterable[dict[str, Any]]) -> str:
    """The header and one line per entry, as ``list_entries`` shapes them."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(COLUMNS)
    for entry in entries:
        writer.writerow([_cell(column, entry[column]) for column in COLUMNS])
    return UTF8_BOM + out.getvalue()
