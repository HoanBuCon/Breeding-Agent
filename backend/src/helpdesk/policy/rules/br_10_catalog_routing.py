"""BR-10 routing part: where a catalogue request goes (queue it, or ask the approver)."""

from helpdesk.models.enums import EmploymentStatus
from helpdesk.policy.approvers import select_approver
from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind

ALLOWED = "allowed"
APPROVAL_REQUIRED = "approval_required"


class CatalogRoutingRule:
    id = "BR-10"
    kind: RuleKind = "routing"
    channels: frozenset[Channel] = frozenset({"agent", "portal"})

    def applies_to(self, action: Action) -> bool:
        return action.type is ActionType.REQUEST_CATALOG_ITEM

    def evaluate(self, inp: RuleInput) -> Decision | None:
        requester_id = inp.ctx.effective_employee_id
        requester = inp.state.employee(requester_id) if requester_id is not None else None
        if requester_id is None or requester is None:
            return block(
                self.id,
                "denied",
                "requester_unknown",
                "Bạn cần đăng nhập để yêu cầu phần mềm hoặc thiết bị.",
            )
        if requester.employment_status != EmploymentStatus.ACTIVE.value:
            return block(
                self.id,
                "denied",
                "requester_inactive",
                "Chỉ nhân viên đang làm việc mới được yêu cầu phần mềm hoặc thiết bị. "
                "Vui lòng liên hệ bộ phận IT nếu có nhầm lẫn.",
            )
        code = inp.action.item_code
        item = inp.state.catalog_item(code) if code else None
        if item is None:
            return block(
                self.id,
                "denied",
                "item_not_in_catalog",
                "Món này không có trong danh mục. Có thể ghi nhận để quản trị IT xem xét "
                "bổ sung vào danh mục.",
            )
        if item.policy == ALLOWED:
            return allow(self.id, "queue_directly")
        if item.policy != APPROVAL_REQUIRED:
            return None  # banned: the guard decides
        primary = item.owner_employee_id or inp.state.department_head_id(requester.department_code)
        approver_id = select_approver(primary, requester_id, inp.state)
        if approver_id is None:
            return block(
                self.id,
                "denied",
                "no_eligible_approver",
                "Hiện chưa xác định được người duyệt phù hợp. "
                "Tôi sẽ chuyển yêu cầu cho bộ phận IT xử lý.",
            )
        return Decision(
            outcome="needs_approval",
            rule_ids=(self.id,),
            reason="approval_required",
            user_hint=f"Món này cần được phê duyệt trước khi cấp. {item.policy_note}".strip(),
            approver_id=approver_id,
        )
