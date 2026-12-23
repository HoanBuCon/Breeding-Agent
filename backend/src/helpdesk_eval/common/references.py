"""Scenario references (``employee:NV0031``, ``head_of:KT``, ``$conversation``...) resolved to ids,
and time expressions (``$now-2h``) resolved against the run's frozen start.

This is the only place that knows what a reference means; everything else receives plain values.
"""

from collections.abc import Callable
from datetime import datetime
from typing import Any

from sqlalchemy import Engine, text

from helpdesk_eval.common.scenario_parts import (
    CONVERSATION_REFERENCE,
    REFERENCE,
    NotNull,
    is_now_expression,
    now_offset,
)

# Each query takes the code written after the colon and returns one id.
_QUERIES: dict[str, str] = {
    "employee": "SELECT id FROM employees WHERE code = :code",
    "account_of": (
        "SELECT a.id FROM accounts a JOIN employees e ON e.id = a.employee_id WHERE e.code = :code"
    ),
    "device_of": (
        "SELECT d.id FROM registered_devices d JOIN employees e ON e.id = d.employee_id "
        "WHERE e.code = :code AND d.is_active"
    ),
    "head_of": (
        "SELECT d.head_employee_id FROM departments d WHERE d.code = :code "
        "AND d.head_employee_id IS NOT NULL"
    ),
    "group": "SELECT id FROM groups WHERE code = :code",
    "resource": "SELECT id FROM resources WHERE code = :code",
    "department": "SELECT id FROM departments WHERE code = :code",
}


class UnresolvedReference(LookupError):
    """The reference is well formed but the database has no such row."""


class ReferenceResolver:
    """Resolves references against one run database. Results are cached: ids do not change
    during a run except through the patch, which is applied before the first lookup."""

    def __init__(
        self, engine: Engine, started_at: datetime, conversation_id: int | None = None
    ) -> None:
        self._engine = engine
        self._started_at = started_at
        self._conversation_id = conversation_id
        self._cache: dict[str, int] = {}

    def with_conversation(self, conversation_id: int) -> "ReferenceResolver":
        return ReferenceResolver(self._engine, self._started_at, conversation_id)

    def resolve(self, value: Any) -> Any:
        """Strings that are references become ids, also inside lists; anything else
        is returned unchanged."""
        if isinstance(value, str):
            return self._resolve_text(value)
        if isinstance(value, list):
            return [self.resolve(item) for item in value]
        return value

    def resolve_where(self, where: dict[str, Any]) -> dict[str, Any]:
        return {key: _keep_marker(condition, self.resolve) for key, condition in where.items()}

    def _resolve_text(self, text_value: str) -> Any:
        if is_now_expression(text_value):
            return self._started_at + now_offset(text_value)
        if text_value == CONVERSATION_REFERENCE:
            if self._conversation_id is None:
                raise UnresolvedReference("$conversation used before the conversation exists")
            return self._conversation_id
        match = REFERENCE.match(text_value)
        if match is None:
            return text_value
        if text_value not in self._cache:
            self._cache[text_value] = self._lookup(match.group(1), match.group(2), text_value)
        return self._cache[text_value]

    def _lookup(self, kind: str, code: str, reference: str) -> int:
        with self._engine.connect() as connection:
            found = connection.execute(text(_QUERIES[kind]), {"code": code}).scalar()
        if found is None:
            raise UnresolvedReference(f"{reference} matches no row in this database")
        return int(found)


def _keep_marker(condition: Any, resolve: Callable[[Any], Any]) -> Any:
    return condition if isinstance(condition, NotNull) else resolve(condition)
