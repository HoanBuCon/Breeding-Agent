"""BR-07: route an access request to "grant now" or "needs approval"."""

from helpdesk.models.enums import EmploymentStatus
from helpdesk.policy.approvers import select_approver
from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind

NORMAL_SENSITIVITY = "normal"  # BR-07
SHARED_MAILBOX = "shared_mailbox"  # BR-07: always needs approval


class AccessRoutingRule:
    id = "BR-07"
    kind: RuleKind = "routing"
    channels: frozenset[Channel] = frozenset({"agent", "portal"})

    def applies_to(self, action: Action) -> bool:
        return action.type is ActionType.REQUEST_ACCESS

    def evaluate(self, inp: RuleInput) -> Decision | None:
        requester_id = inp.ctx.effective_employee_id
        requester = inp.state.employee(requester_id) if requester_id is not None else None
        if requester_id is None or requester is None:
            return block(
                self.id,
                "denied",
                "requester_unknown",
                "Bạn cần đăng nhập để yêu cầu cấp quyền truy cập.",
            )
        if requester.employment_status != EmploymentStatus.ACTIVE.value:
            return block(
                self.id,
                "denied",
                "requester_inactive",
                "Chỉ nhân viên đang làm việc mới được cấp quyền truy cập. "
                "Vui lòng liên hệ bộ phận IT nếu có nhầm lẫn.",
            )
        code = inp.action.resource_code
        resource = inp.state.resource(code) if code else None
        if resource is None:
            return block(
                self.id,
                "denied",
                "resource_not_found",
                "Không tìm thấy tài nguyên bạn yêu cầu. "
                "Vui lòng kiểm tra lại mã hoặc tên tài nguyên.",
            )
        # The department is read from the database, never from the (client-influenced) ctx.
        same_scope = (
            resource.department_code is None
            or resource.department_code == requester.department_code
        )
        if (
            resource.sensitivity == NORMAL_SENSITIVITY
            and resource.type != SHARED_MAILBOX
            and same_scope
        ):
            return allow(self.id, "auto_grant")
        approver_id = select_approver(resource.owner_employee_id, requester_id, inp.state)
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
            user_hint="Yêu cầu này cần được người có thẩm quyền phê duyệt trước khi cấp quyền.",
            approver_id=approver_id,
        )
