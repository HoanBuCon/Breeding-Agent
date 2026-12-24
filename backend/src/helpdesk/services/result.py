"""What every data-changing service returns."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from helpdesk.models.enums import ExternalOperationKind
from helpdesk.policy.context import ActionContext
from helpdesk.policy.decision import Decision

# A service that is given one works on an external account system: it calls it under its own locks,
# to bring the copy in this database up to date before the rules look, and returns the change to be
# made instead of making it.
RefreshCopy = Callable[[Session], None]


@dataclass(frozen=True, slots=True)
class PendingChange:
    """A change the rules allowed that the external system still has to make. ``context`` and
    ``decision`` are those that authorised it."""

    kind: ExternalOperationKind
    employee_id: int
    account_id: int
    context: ActionContext
    decision: Decision
    target_code: str = ""
    params: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ServiceResult:
    """Policy denials are returned, not raised, so their audit row commits with the caller.

    ``data`` must never contain an OTP or a password: it ends up in traces and in LLM context.
    """

    decision: Decision
    data: dict[str, Any] = field(default_factory=dict)
    pending: PendingChange | None = None

    @property
    def ok(self) -> bool:
        return self.decision.outcome == "allow"


def result_content(
    status: str,
    data: dict[str, Any] | None = None,
    rule_ids: Sequence[str] = (),
    hint: str = "",
) -> dict[str, Any]:
    """The shape of a tool result, as the model reads it and the trace stores it."""
    return {
        "status": status,
        "data": data or {},
        "policy": {"rule_ids": list(rule_ids), "hint": hint},
    }
