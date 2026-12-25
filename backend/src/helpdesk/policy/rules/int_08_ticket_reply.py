"""FR-INT-08, FR-TKT-10: only the requester answers on their own ticket, on the portal or by asking
the agent to pass on their words."""

from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind


def _is_requester(inp: RuleInput) -> bool:
    ctx, ticket_id = inp.ctx, inp.action.ticket_id
    if ticket_id is None:
        return False
    if ctx.channel == "portal":
        person = ctx.actor_employee_id
    elif ctx.channel == "agent":
        # Someone who is not logged in reaches only the tickets of this very conversation.
        if (
            ctx.conversation_id is not None
            and inp.state.ticket_conversation_id(ticket_id) == ctx.conversation_id
        ):
            return True
        person = ctx.authenticated_employee_id
    else:
        return False
    return person is not None and inp.state.ticket_requester_id(ticket_id) == person


class TicketReplyRule:
    id = "INT-08"
    kind: RuleKind = "invariant"
    channels: frozenset[Channel] = frozenset({"agent", "portal", "system"})

    def applies_to(self, action: Action) -> bool:
        return action.type == ActionType.REPLY_TO_TICKET

    def evaluate(self, inp: RuleInput) -> Decision | None:
        if not _is_requester(inp):
            return block(
                self.id,
                "denied",
                "not_requester",
                "Chỉ người yêu cầu mới trả lời được trên ticket của mình.",
            )
        return allow(self.id, "requester")
