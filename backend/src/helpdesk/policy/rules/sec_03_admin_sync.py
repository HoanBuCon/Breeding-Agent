"""NFR-SEC-03: asking for the ticket sync to be tried again is for ``it_admin`` (FR-PLT-06).

An invariant on every channel: with no rule to speak for it the engine would allow the action.
"""

from helpdesk.contract.enums import EmployeeRole
from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind


class AdminSyncRule:
    id = "SEC-03"
    kind: RuleKind = "invariant"
    channels: frozenset[Channel] = frozenset({"agent", "portal", "system"})

    def applies_to(self, action: Action) -> bool:
        return action.type == ActionType.RETRY_TICKET_SYNC

    def evaluate(self, inp: RuleInput) -> Decision | None:
        ctx = inp.ctx
        if (
            ctx.channel != "portal"
            or ctx.actor_employee_id is None
            or ctx.role != EmployeeRole.IT_ADMIN.value
        ):
            return block(
                self.id,
                "denied",
                "admin_only",
                "Chỉ quản trị IT mới yêu cầu đồng bộ lại được.",
            )
        return allow(self.id, "admin")
