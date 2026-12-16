"""BR-10 guard part: banned items and the per-person limit of a device group.

Also checked right before an approved request is executed (BR-09), since the item may have been
banned after the request was made.
"""

from datetime import timedelta

from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import block
from helpdesk.policy.rules.base import RuleInput, RuleKind
from helpdesk.policy.state import CatalogItemView

BANNED = "banned"
HARDWARE = "hardware"
FULFIL_CATALOG_ITEM = "fulfil_catalog_item"
ITEM_CODE_PARAM = "item_code"
DEVICE_LIMIT_PER_GROUP = 1  # BR-10
DEVICE_LIMIT_WINDOW = timedelta(days=180)  # BR-10: how long a delivered device keeps counting


class CatalogGuardRule:
    id = "BR-10"
    kind: RuleKind = "guard"
    channels: frozenset[Channel] = frozenset({"agent", "portal", "system"})

    def applies_to(self, action: Action) -> bool:
        return action.type in (ActionType.REQUEST_CATALOG_ITEM, ActionType.EXECUTE_APPROVAL)

    def evaluate(self, inp: RuleInput) -> Decision | None:
        item = self._item(inp)
        if item is None:
            return None  # an unknown item is the routing rule's business
        if item.policy == BANNED:
            return block(
                self.id,
                "denied",
                "item_banned",
                f"Món này bị cấm theo quy định của công ty. {item.policy_note}".strip(),
            )
        if inp.action.type is ActionType.REQUEST_CATALOG_ITEM:
            return self._check_device_limit(inp, item)
        return None

    def _item(self, inp: RuleInput) -> CatalogItemView | None:
        if inp.action.type is ActionType.REQUEST_CATALOG_ITEM:
            code = inp.action.item_code
        else:
            approval_id = inp.action.approval_id
            approval = inp.state.approval(approval_id) if approval_id is not None else None
            if approval is None or approval.action_type != FULFIL_CATALOG_ITEM:
                return None
            code = approval.action_params.get(ITEM_CODE_PARAM)
        return inp.state.catalog_item(code) if isinstance(code, str) else None

    def _check_device_limit(self, inp: RuleInput, item: CatalogItemView) -> Decision | None:
        requester_id = inp.ctx.effective_employee_id
        if item.kind != HARDWARE or item.limit_group is None or requester_id is None:
            return None
        used = inp.state.requests_in_limit_group(
            requester_id, item.limit_group, item.code, inp.clock.now() - DEVICE_LIMIT_WINDOW
        )
        if used < DEVICE_LIMIT_PER_GROUP:
            return None
        return block(
            self.id,
            "denied",
            "device_limit_reached",
            "Mỗi người chỉ được một thiết bị cùng nhóm này, đang mở hoặc đã giao trong "
            f"{DEVICE_LIMIT_WINDOW.days} ngày gần đây. Nếu cần đổi hoặc thay, vui lòng "
            "liên hệ bộ phận IT.",
        )
