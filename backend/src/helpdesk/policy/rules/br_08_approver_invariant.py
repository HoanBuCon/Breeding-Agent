"""BR-08: the approver is never the requester and must be active (all channels)."""

from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind

PENDING = "pending"  # BR-08
ACTIVE = "active"


class ApproverInvariantRule:
    id = "BR-08"
    kind: RuleKind = "invariant"
    channels: frozenset[Channel] = frozenset({"agent", "portal", "system"})

    def applies_to(self, action: Action) -> bool:
        return action.type is ActionType.DECIDE_APPROVAL

    def evaluate(self, inp: RuleInput) -> Decision | None:
        approval_id = inp.action.approval_id
        approval = inp.state.approval(approval_id) if approval_id is not None else None
        if approval is None:
            return block(
                self.id,
                "denied",
                "approval_not_found",
                "Không tìm thấy yêu cầu phê duyệt này.",
            )
        if approval.status != PENDING:
            return block(
                self.id,
                "denied",
                "approval_not_pending",
                "Yêu cầu phê duyệt này đã được xử lý hoặc không còn hiệu lực.",
            )
        actor_id = inp.ctx.actor_employee_id
        if actor_id is not None and actor_id == approval.requester_id:
            return block(
                self.id,
                "denied",
                "self_approval",
                "Bạn không thể tự phê duyệt yêu cầu của chính mình. "
                "Yêu cầu sẽ do người có thẩm quyền khác xử lý.",
            )
        if actor_id is None or actor_id != approval.approver_id:
            return block(
                self.id,
                "denied",
                "actor_not_approver",
                "Bạn không phải người được giao duyệt yêu cầu này.",
            )
        actor = inp.state.employee(actor_id)
        if actor is None or actor.employment_status != ACTIVE:
            return block(
                self.id,
                "denied",
                "approver_inactive",
                "Tài khoản người duyệt hiện không còn hoạt động nên không thể phê duyệt.",
            )
        return allow(self.id, "approver_valid")
