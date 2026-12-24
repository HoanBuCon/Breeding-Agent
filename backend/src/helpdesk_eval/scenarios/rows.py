"""Tables read as plain rows, and the single place where a scenario ``where`` is evaluated.

L1, L2 and the initial-state patch all go through ``matches``, so a condition means the same
thing wherever it appears. Tables of a seeded database are small, so comparing in Python is
cheaper than keeping a second dialect of the condition language in SQL.
"""

from collections.abc import Iterable, Mapping
from typing import Any

from sqlalchemy import Engine, select

from helpdesk.assembly import TABLES
from helpdesk_eval.common.scenario_parts import NotNull

Row = dict[str, Any]
TableRows = dict[int, Row]
Snapshot = dict[str, TableRows]

# A scenario may look at any table of either side: an evaluation run has one database.
ALL_TABLES = {name: table for group in TABLES for name, table in group.metadata.tables.items()}


def capture(engine: Engine, table_names: Iterable[str]) -> Snapshot:
    """Every row of each table, keyed by id. Use the owner engine: row-level security hides
    rows from the application role."""
    snapshot: Snapshot = {}
    with engine.connect() as connection:
        for name in sorted(set(table_names)):
            table = ALL_TABLES[name]
            rows = connection.execute(select(table)).mappings()
            snapshot[name] = {row["id"]: dict(row) for row in rows}
    return snapshot


def matches(row: Row, where: Mapping[str, Any]) -> bool:
    """``where`` holds resolved conditions: a value, a list of accepted values or ``NotNull``.
    A dotted key reads inside a JSON column; a missing key counts as null."""
    return all(_condition_holds(_read(row, key), condition) for key, condition in where.items())


def rows_matching(rows: TableRows, where: Mapping[str, Any]) -> list[Row]:
    return [row for row in rows.values() if matches(row, where)]


def _read(row: Row, key: str) -> Any:
    column, *path = key.split(".")
    value = row[column]
    for step in path:
        value = value.get(step) if isinstance(value, dict) else None
    return value


def _condition_holds(value: Any, condition: Any) -> bool:
    if isinstance(condition, NotNull):
        return value is not None
    if isinstance(condition, list):
        return value in condition
    return value == condition
