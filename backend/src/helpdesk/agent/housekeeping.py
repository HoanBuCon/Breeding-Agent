"""Jobs the API runs at startup and ``helpdesk-admin`` runs on demand; there is no scheduler
(SRS FR-TKT-08). Each opens its own transaction on the ``system`` channel."""

import logging
from typing import Any

from helpdesk.core.run_context import RunContext
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import ticket_lifecycle

logger = logging.getLogger(__name__)


def run_ticket_lifecycle(rc: RunContext, policy: PolicyEngine) -> dict[str, list[str]]:
    """Close the tickets whose reopen window ended and resolve those unanswered for too long.
    Flags the overdue ones and sweeps the approvals. Returns the numbers of what changed, by kind
    (see ``apply_ticket_lifecycle``)."""
    ctx = ActionContext(
        channel="system", policy_mode=rc.settings.policy_mode, request_id="ticket-lifecycle"
    )
    with rc.session_factory() as session:
        result = ticket_lifecycle.apply_ticket_lifecycle(
            session, ctx, policy=policy, clock=rc.clock
        )
        session.commit()
    report: dict[str, Any] = result.data
    logger.info(
        "ticket lifecycle run",
        extra={key: len(numbers) for key, numbers in report.items()},
    )
    return report
