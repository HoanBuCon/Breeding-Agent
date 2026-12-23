"""BR-08: the approver is never the requester and must be active (all channels).

Checked twice: when the approver decides, and again right before the approved action runs, since
the approver may have left in between.
"""

from helpdesk.models.enums import EmploymentStatus
from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind
from helpdesk.policy.state import ApprovalView

PENDING = "pending"  # BR-08


class ApproverInvariantRule:
    id = "BR-08"
    kind: RuleKind = "invariant"
    channels: frozenset[Channel] = frozenset({"agent", "portal", "system"})

    def applies_to(self, action: Action) -> bool:
        return action.type in (ActionType.DECIDE_APPROVAL, ActionType.EXECUTE_APPROVAL)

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
        if inp.action.type is ActionType.DECIDE_APPROVAL:
            return self._check_decision(inp, approval)
        return self._check_approver(inp, approval)

    def _check_decision(self, inp: RuleInput, approval: ApprovalView) -> Decision:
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
        return self._check_approver(inp, approval)

    def _check_approver(self, inp: RuleInput, approval: ApprovalView) -> Decision:
        if approval.approver_id == approval.requester_id:
            return block(
                self.id,
                "denied",
                "self_approval",
                "Người duyệt không được trùng với người yêu cầu.",
            )
        approver = inp.state.employee(approval.approver_id)
        if approver is None or approver.employment_status != EmploymentStatus.ACTIVE.value:
            return block(
                self.id,
                "denied",
                "approver_inactive",
                "Tài khoản người duyệt hiện không còn hoạt động nên không thể phê duyệt.",
            )
        return allow(self.id, "approver_valid")
