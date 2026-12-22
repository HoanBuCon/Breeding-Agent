"""BR-11: joiner and mover are for HR, leaver for HR or the head of that person's department.

An invariant on every channel: with no rule to speak for it the engine would allow the action.
IT staff and privileged accounts (BR-05) are never handled here, and nobody moves or removes
themselves.
"""

from helpdesk.models.enums import EmployeeRole, EmploymentStatus
from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind
from helpdesk.policy.rules.sec_03_staff_only import STAFF_ROLES
from helpdesk.policy.state import EmployeeView

_ACTIONS = (
    ActionType.ONBOARD_EMPLOYEE,
    ActionType.TRANSFER_EMPLOYEE,
    ActionType.OFFBOARD_EMPLOYEE,
)


class JoinerMoverLeaverRule:
    id = "BR-11"
    kind: RuleKind = "invariant"
    channels: frozenset[Channel] = frozenset({"agent", "portal", "system"})

    def applies_to(self, action: Action) -> bool:
        return action.type in _ACTIONS

    def evaluate(self, inp: RuleInput) -> Decision | None:
        requester = self._active_requester(inp)
        target_id = inp.action.target_employee_id
        target = inp.state.employee(target_id) if target_id is not None else None
        if requester is None or not self._may_act(inp, requester, target):
            return block(
                self.id,
                "denied",
                "jml_not_allowed",
                "Chỉ phòng Nhân sự được tiếp nhận và chuyển phòng nhân viên; việc cho nghỉ "
                "do phòng Nhân sự hoặc trưởng phòng của người đó thực hiện.",
            )
        if target is None:
            return allow(self.id, "unknown_target")  # the service answers "not found"
        if target.id == requester.id:
            return block(
                self.id,
                "denied",
                "jml_on_self",
                "Bạn không thể tự thực hiện thao tác này với chính mình.",
            )
        if self._is_protected(inp, target):
            return block(
                self.id,
                "denied",
                "jml_target_protected",
                "Đây là tài khoản đặc quyền hoặc của nhân viên IT. "
                "Vui lòng liên hệ quản trị IT để xử lý trực tiếp.",
            )
        return allow(self.id, "jml_requester_allowed")

    def _active_requester(self, inp: RuleInput) -> EmployeeView | None:
        # A login is required: an OTP only proves who may reset their own password.
        requester_id = inp.ctx.authenticated_employee_id
        requester = inp.state.employee(requester_id) if requester_id is not None else None
        if requester is None or requester.employment_status != EmploymentStatus.ACTIVE.value:
            return None
        return requester

    def _may_act(
        self, inp: RuleInput, requester: EmployeeView, target: EmployeeView | None
    ) -> bool:
        if requester.role == EmployeeRole.HR.value:
            return True
        return (
            inp.action.type is ActionType.OFFBOARD_EMPLOYEE
            and target is not None
            and inp.state.department_head_id(target.department_code) == requester.id
        )

    def _is_protected(self, inp: RuleInput, target: EmployeeView) -> bool:
        if target.role in STAFF_ROLES:
            return True
        account = inp.state.account(target.id)
        return account is not None and account.is_privileged
