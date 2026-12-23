"""Jobs the API runs at startup and ``helpdesk-admin`` runs on demand; there is no scheduler
(SRS FR-TKT-08). Each opens its own transaction on the ``system`` channel."""

import logging
from typing import TypedDict, cast

from helpdesk.core.run_context import RunContext
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.desk import ticket_lifecycle

logger = logging.getLogger(__name__)


class LifecycleReport(TypedDict):
    """Numbers of the tickets and approvals one run touched, by what happened to them."""

    closed: list[str]
    resolved: list[str]
    overdue: list[str]
    expired: list[str]
    reassigned: list[str]
    unrouted: list[str]
    skipped: list[str]


def run_ticket_lifecycle(rc: RunContext, policy: PolicyEngine) -> LifecycleReport:
    """Close the tickets whose reopen window ended and resolve those unanswered for too long.
    Flags the overdue ones and sweeps the approvals (see ``apply_ticket_lifecycle``)."""
    ctx = ActionContext(
        channel="system", policy_mode=rc.settings.policy_mode, request_id="ticket-lifecycle"
    )
    with rc.session_factory() as session:
        result = ticket_lifecycle.apply_ticket_lifecycle(
            session, ctx, policy=policy, clock=rc.clock
        )
        session.commit()
    report = cast(LifecycleReport, result.data)
    logger.info(
        "ticket lifecycle run",
        extra={key: len(numbers) for key, numbers in result.data.items()},
    )
    return report
