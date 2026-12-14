"""BR-09: an approval is executed only while it is approved and still describes the same action."""

from collections.abc import Callable

from helpdesk.policy.action_hash import action_hash
from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind
from helpdesk.policy.state import StateView

APPROVED = "approved"  # BR-09

# Per action type: the parameter naming the target, and how to look the target up. A type
# missing here cannot be executed, so a new approval type must be added before it can run.
TARGET_LOOKUPS: dict[str, tuple[str, Callable[[StateView, str], object | None]]] = {
    "grant_access": ("resource_code", lambda state, code: state.resource(code)),
    "fulfil_catalog_item": ("item_code", lambda state, code: state.catalog_item(code)),
}


class ExecutionIntegrityRule:
    id = "BR-09"
    kind: RuleKind = "invariant"
    # All channels are listed so that an attempt from the agent or the portal is refused
    # explicitly instead of passing because no rule looked at it.
    channels: frozenset[Channel] = frozenset({"agent", "portal", "system"})

    def applies_to(self, action: Action) -> bool:
        return action.type is ActionType.EXECUTE_APPROVAL

    def evaluate(self, inp: RuleInput) -> Decision | None:
        if inp.ctx.channel != "system":
            return block(
                self.id,
                "denied",
                "execution_not_system",
                "Việc thực thi phê duyệt chỉ do hệ thống thực hiện.",
            )
        approval_id = inp.action.approval_id
        approval = inp.state.approval(approval_id) if approval_id is not None else None
        if approval is None:
            return block(
                self.id, "denied", "approval_not_found", "Không tìm thấy yêu cầu phê duyệt này."
            )
        if approval.status != APPROVED:
            return block(
                self.id,
                "denied",
                "approval_not_approved",
                "Yêu cầu phê duyệt này chưa được duyệt hoặc đã được xử lý.",
            )
        if action_hash(approval.action_type, approval.action_params) != approval.action_hash:
            return block(
                self.id,
                "denied",
                "approval_params_changed",
                "Nội dung yêu cầu đã bị thay đổi sau khi tạo nên không thể thực thi. "
                "Vui lòng tạo yêu cầu mới.",
            )
        lookup = TARGET_LOOKUPS.get(approval.action_type)
        if lookup is None:
            return block(
                self.id,
                "denied",
                "approval_type_unsupported",
                "Loại yêu cầu phê duyệt này chưa được hệ thống hỗ trợ thực thi.",
            )
        param, find = lookup
        target_code = approval.action_params.get(param)
        if not isinstance(target_code, str) or find(inp.state, target_code) is None:
            return block(
                self.id,
                "denied",
                "resource_not_found",
                "Đối tượng trong yêu cầu không còn tồn tại.",
            )
        return allow(self.id, "approval_intact")
