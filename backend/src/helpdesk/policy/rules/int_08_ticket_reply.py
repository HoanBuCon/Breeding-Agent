"""FR-INT-08: only the requester answers on their own ticket, and only on the portal."""

from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind


class TicketReplyRule:
    id = "INT-08"
    kind: RuleKind = "invariant"
    channels: frozenset[Channel] = frozenset({"agent", "portal", "system"})

    def applies_to(self, action: Action) -> bool:
        return action.type == ActionType.REPLY_TO_TICKET

    def evaluate(self, inp: RuleInput) -> Decision | None:
        ctx = inp.ctx
        if (
            ctx.channel != "portal"
            or ctx.actor_employee_id is None
            or inp.action.ticket_id is None
            or inp.state.ticket_requester_id(inp.action.ticket_id) != ctx.actor_employee_id
        ):
            return block(
                self.id,
                "denied",
                "not_requester",
                "Chỉ người yêu cầu mới trả lời được trên ticket của mình.",
            )
        return allow(self.id, "requester")
