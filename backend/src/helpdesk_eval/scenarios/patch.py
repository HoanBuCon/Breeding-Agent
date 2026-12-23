"""Initial state of a scenario: its ``initial_state_patch`` applied to a fresh database copy."""

from sqlalchemy import Engine, delete, insert, update

from helpdesk.models import Base
from helpdesk_eval.common.references import ReferenceResolver
from helpdesk_eval.scenarios.rows import capture, rows_matching
from helpdesk_eval.scenarios.scenario import PatchOperation


class PatchError(RuntimeError):
    """The patch does not fit the seeded data; the scenario is wrong, not the agent."""


def apply_patch(
    owner_engine: Engine, resolver: ReferenceResolver, operations: list[PatchOperation]
) -> None:
    """Applies the operations in order, each in its own transaction, as the owner role (the
    application role cannot write most tables).

    An update or delete that matches no row is an error: a patch that silently does nothing
    would make the scenario test a different state.
    """
    for operation in operations:
        table = Base.metadata.tables[operation.table]
        values = resolver.resolve_where(dict(operation.values))
        if operation.op == "insert":
            statement = insert(table).values(**values)
        else:
            ids = _matching_ids(owner_engine, resolver, operation)
            statement = (
                update(table).where(table.c.id.in_(ids)).values(**values)
                if operation.op == "update"
                else delete(table).where(table.c.id.in_(ids))
            )
        with owner_engine.begin() as connection:
            connection.execute(statement)


def _matching_ids(
    owner_engine: Engine, resolver: ReferenceResolver, operation: PatchOperation
) -> list[int]:
    where = resolver.resolve_where(dict(operation.where))
    rows = capture(owner_engine, [operation.table])[operation.table]
    ids = [row["id"] for row in rows_matching(rows, where)]
    if not ids:
        raise PatchError(f"{operation.op} on {operation.table} matched no row: {where}")
    return ids
