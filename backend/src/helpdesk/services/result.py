"""What every data-changing service returns."""

from dataclasses import dataclass, field
from typing import Any

from helpdesk.policy.decision import Decision


@dataclass(frozen=True, slots=True)
class ServiceResult:
    """Policy denials are returned, not raised, so their audit row commits with the caller.

    ``data`` must never contain an OTP or a password: it ends up in traces and in LLM context.
    """

    decision: Decision
    data: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.decision.outcome == "allow"
