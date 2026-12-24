"""NFR-SEC-03: the ticket desk is for IT staff, whatever the caller sends.

The API checks the role of every endpoint too; this rule keeps the service itself closed to a
caller that forgot to.
"""

from helpdesk.models.enums import STAFF_ROLES
from helpdesk.policy.context import DESK_ACTIONS, Action, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind


class StaffOnlyRule:
    id = "SEC-03"
    kind: RuleKind = "invariant"
    channels: frozenset[Channel] = frozenset({"portal"})

    def applies_to(self, action: Action) -> bool:
        return action.type in DESK_ACTIONS

    def evaluate(self, inp: RuleInput) -> Decision | None:
        ctx = inp.ctx
        if ctx.actor_employee_id is None or ctx.role not in STAFF_ROLES:
            return block(
                self.id,
                "denied",
                "staff_only",
                "Chỉ nhân viên IT mới xử lý được ticket trên cổng IT.",
            )
        return allow(self.id, "staff")
