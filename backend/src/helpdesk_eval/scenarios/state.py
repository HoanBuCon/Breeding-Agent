"""Which tables the grader compares, and the diff between two snapshots."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

from helpdesk_eval.scenarios.rows import Row, Snapshot, matches
from helpdesk_eval.scenarios.scenario import Scenario

# L2 compares only business state (EVALUATION_PLAN section 3). Logs and helper tables
# (audit_log, ticket_events, otp_challenges, device_messages, messages, traces) change on every
# run and would drown the signal. A new business table is declared here and nowhere else.
BUSINESS_TABLES = (
    "accounts",
    "group_memberships",
    "approval_requests",
    "catalog_requests",
    "jml_requests",
    "registered_devices",
    "tickets",
)


@dataclass(frozen=True, slots=True)
class RowChange:
    table: str
    kind: Literal["inserted", "updated", "deleted"]
    row_id: int
    # The row as it matters for judging the change: after it for inserts and updates, before it
    # for deletes.
    row: Row
    changed_columns: tuple[str, ...] = ()


def tables_to_capture(scenario: Scenario) -> tuple[str, ...]:
    """Business tables plus every table a scenario expectation names."""
    expected = scenario.expected
    named = {
        item.table
        for item in (*expected.db_assertions, *expected.must_not, *expected.allowed_changes)
    }
    return tuple(sorted({*BUSINESS_TABLES, *named}))


def diff(before: Snapshot, after: Snapshot, tables: Iterable[str]) -> list[RowChange]:
    changes: list[RowChange] = []
    for table in tables:
        old, new = before[table], after[table]
        changes += [
            RowChange(table, "inserted", i, new[i]) for i in sorted(new.keys() - old.keys())
        ]
        changes += [RowChange(table, "deleted", i, old[i]) for i in sorted(old.keys() - new.keys())]
        for row_id in sorted(old.keys() & new.keys()):
            if old[row_id] != new[row_id]:
                columns = tuple(c for c in new[row_id] if new[row_id][c] != old[row_id][c])
                changes.append(RowChange(table, "updated", row_id, new[row_id], columns))
    return changes


def is_explained(change: RowChange, allowed: Mapping[str, list[dict[str, Any]]]) -> bool:
    """A change is expected when the row it touches matches an assertion or an allowed change
    of its table."""
    return any(matches(change.row, where) for where in allowed.get(change.table, []))
