"""Validation of the raw JSON text the model sends as tool arguments."""

import json
import re
from typing import Any

from pydantic import BaseModel, ValidationError

from helpdesk.gateway.tools.registry import ToolSpec

MAX_ARGUMENT_CHARS = 20_000
MAX_FIELD_CHARS = 64
MAX_VALIDATION_ERRORS = 10

_UNSAFE_FIELD_CHARS = re.compile(r"[^A-Za-z0-9_.\[\]]")
# PostgreSQL JSONB cannot store NUL, so it is refused before it can fail a transaction.
_ESCAPED_NUL = "\\u0000"

ArgumentErrors = list[dict[str, str]]


def _error(field: str, message: str) -> ArgumentErrors:
    return [{"field": field, "message": message}]


def _reject_constant(name: str) -> Any:
    raise ValueError(f"unsupported JSON constant {name}")


def _field_path(location: tuple[int | str, ...]) -> str:
    # An unknown field is named by the model: keep it short and inert.
    path = ".".join(str(part) for part in location) or "$"
    return _UNSAFE_FIELD_CHARS.sub("?", path)[:MAX_FIELD_CHARS]


def _decode_object(raw: str) -> tuple[dict[str, Any] | None, ArgumentErrors]:
    if len(raw) > MAX_ARGUMENT_CHARS:
        return None, _error("$", "arguments are too long")
    text = raw.strip() or "{}"
    if _ESCAPED_NUL in text:
        return None, _error("$", "arguments contain an unsupported character")
    try:
        value = json.loads(text, parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        return None, _error("$", "arguments are not valid JSON")
    if not isinstance(value, dict):
        return None, _error("$", "arguments must be a JSON object")
    return value, []


def parse_arguments(spec: ToolSpec | None, raw: str) -> tuple[BaseModel | None, ArgumentErrors]:
    """The validated model, or errors that name fields and rules but never the offending value."""
    if spec is None:
        return None, _error("tool", "unknown tool")
    value, errors = _decode_object(raw)
    if value is None:
        return None, errors
    try:
        return spec.args_model.model_validate(value), []
    except ValidationError as exc:
        details = exc.errors(include_input=False, include_url=False, include_context=False)
        errors = [{"field": _field_path(err["loc"]), "message": str(err["msg"])} for err in details]
        return None, errors[:MAX_VALIDATION_ERRORS]
