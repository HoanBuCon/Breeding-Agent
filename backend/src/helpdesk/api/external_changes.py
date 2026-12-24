"""Endpoints whose change is made on an external account system (ADR-021): record it in the
request transaction, carry it out after the commit, and say where it stands."""

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from helpdesk.api.schemas.common import OperationStatus
from helpdesk.models.enums import ExternalOperationState
from helpdesk.services.integration.identity_operations import IdentityOperations, Observation
from helpdesk.services.result import PendingChange

_STATUS: dict[ExternalOperationState, OperationStatus] = {
    ExternalOperationState.DONE: "done",
    ExternalOperationState.PENDING: "pending",
    ExternalOperationState.FAILED: "failed",
    ExternalOperationState.MANUAL: "manual",
}


@dataclass(frozen=True)
class Recorded:
    operation_id: int
    attempt: int
    # False: nothing to send, because the change was already pending or is left to an IT admin
    send: bool


def record_change(
    session: Session,
    external: IdentityOperations,
    change: PendingChange,
    observation: Observation | None,
    *,
    approval_id: int | None = None,
) -> Recorded:
    operation, is_new = external.record(session, change, observation, approval_id=approval_id)
    send = is_new and operation.state == ExternalOperationState.PENDING.value
    return Recorded(operation.id, operation.attempts, send)


def carry_out_change(
    external: IdentityOperations, recorded: Recorded
) -> tuple[OperationStatus, dict[str, Any]]:
    """After the commit. Returns the status and what is known of the outcome."""
    if recorded.send:
        external.carry_out(recorded.operation_id, recorded.attempt)
    state, data = external.outcome(recorded.operation_id)
    return _STATUS[state], data
