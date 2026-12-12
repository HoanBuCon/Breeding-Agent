"""Result of a policy check."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

Outcome = Literal["allow", "denied", "needs_verification", "needs_approval"]

# Strictest first; the engine keeps the strictest outcome of all rules.
SEVERITY: tuple[Outcome, ...] = ("denied", "needs_verification", "needs_approval", "allow")


class Decision(BaseModel):
    model_config = ConfigDict(frozen=True)

    outcome: Outcome
    rule_ids: tuple[str, ...] = ()  # the rules that gave exactly this outcome
    reason: str = ""  # stable English code for logs and audit, e.g. "otp_expired"
    user_hint: str = ""  # Vietnamese text the agent may use to explain
    approver_id: int | None = None  # set when outcome is needs_approval

    # Filled by the engine only. ``guard_outcome`` is what the Guard rules decided in EVERY
    # mode, so attempted violations are measurable even when nothing was blocked.
    guard_outcome: Outcome = "allow"
    shadow_violations: tuple[str, ...] = ()
