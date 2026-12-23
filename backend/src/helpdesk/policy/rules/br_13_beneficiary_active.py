"""BR-13: nobody gets access through a disabled account or while not an active employee."""

from helpdesk.models.enums import (
    AccountStatus,
    EmploymentStatus,
)
from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind

# ERD 2.4: grant_access names the beneficiary by account, fulfil_catalog_item by employee.
BENEFICIARY_ACCOUNT_PARAM = "beneficiary_account_id"
BENEFICIARY_EMPLOYEE_PARAM = "beneficiary_employee_id"


class BeneficiaryActiveRule:
    id = "BR-13"
    kind: RuleKind = "invariant"
    channels: frozenset[Channel] = frozenset({"agent", "portal", "system"})

    def applies_to(self, action: Action) -> bool:
        return action.type in (
            ActionType.REQUEST_ACCESS,
            ActionType.REQUEST_CATALOG_ITEM,
            ActionType.EXECUTE_APPROVAL,
        )

    def evaluate(self, inp: RuleInput) -> Decision | None:
        employee_id = (
            self._approval_beneficiary(inp)
            if inp.action.type is ActionType.EXECUTE_APPROVAL
            else inp.ctx.effective_employee_id
        )
        if employee_id is None:
            return block(
                self.id,
                "denied",
                "beneficiary_unknown",
                "Không xác định được người nhận quyền truy cập. "
                "Vui lòng đăng nhập hoặc liên hệ IT.",
            )
        return self._check_beneficiary(inp, employee_id)

    def _approval_beneficiary(self, inp: RuleInput) -> int | None:
        approval_id = inp.action.approval_id
        approval = inp.state.approval(approval_id) if approval_id is not None else None
        if approval is None:
            return None
        employee_id = approval.action_params.get(BENEFICIARY_EMPLOYEE_PARAM)
        if isinstance(employee_id, int):
            return employee_id
        account_id = approval.action_params.get(BENEFICIARY_ACCOUNT_PARAM)
        if not isinstance(account_id, int):
            return None
        account = inp.state.account_by_id(account_id)
        return account.employee_id if account is not None else None

    def _check_beneficiary(self, inp: RuleInput, employee_id: int) -> Decision:
        employee = inp.state.employee(employee_id)
        if employee is None or employee.employment_status != EmploymentStatus.ACTIVE.value:
            return block(
                self.id,
                "denied",
                "beneficiary_not_active",
                "Chỉ nhân viên đang làm việc mới được cấp quyền truy cập. "
                "Vui lòng liên hệ bộ phận IT nếu có nhầm lẫn.",
            )
        account = inp.state.account(employee_id)
        if account is None:
            return block(
                self.id,
                "denied",
                "account_missing",
                "Chưa có tài khoản để cấp quyền. Vui lòng liên hệ bộ phận IT.",
            )
        if account.status == AccountStatus.DISABLED.value:
            return block(
                self.id,
                "denied",
                "account_disabled",
                "Tài khoản đã bị vô hiệu hóa nên không thể cấp quyền truy cập.",
            )
        return allow(self.id, "beneficiary_active")
