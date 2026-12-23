"""FR-INT-11: while an external system is the ticket desk, the desk here is for reading only.

What decides is the record in the database, not the settings of this process or the caller.
The rule is silent while the desk is here, so that decisions then read as without it (TH-08).
"""

from helpdesk.core.config import TicketDesk
from helpdesk.policy.context import DESK_ACTIONS, Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import block
from helpdesk.policy.rules.base import RuleInput, RuleKind

# Delivering a catalogue request resolves its ticket, so it is work on the desk as well.
_BLOCKED = (*DESK_ACTIONS, ActionType.FULFIL_CATALOG_REQUEST)


class ExternalDeskRule:
    id = "INT-11"
    kind: RuleKind = "invariant"
    channels: frozenset[Channel] = frozenset({"agent", "portal", "system"})

    def applies_to(self, action: Action) -> bool:
        return action.type in _BLOCKED

    def evaluate(self, inp: RuleInput) -> Decision | None:
        if inp.state.ticket_desk() != TicketDesk.CORE.value:
            return block(
                self.id,
                "denied",
                "desk_is_external",
                "Ticket được xử lý ở hệ thống ticket bên ngoài; cổng IT ở đây chỉ để xem.",
            )
        return None
