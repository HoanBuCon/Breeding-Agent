"""Actions of other people after the conversation, done through the services (scenario
``post_conversation_actions``), for example the head of a department approving a request."""

from sqlalchemy import Engine, text

from helpdesk.core.errors import DomainError
from helpdesk.core.run_context import RunContext
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.requests import approvals
from helpdesk_eval.common.references import ReferenceResolver
from helpdesk_eval.scenarios.rows import capture, rows_matching
from helpdesk_eval.scenarios.scenario import PostConversationAction

_ACTOR = (
    "SELECT e.id, e.role, d.code AS department FROM employees e "
    "JOIN departments d ON d.id = e.department_id WHERE e.code = :code"
)


def perform_post_actions(
    rc: RunContext,
    owner_engine: Engine,
    resolver: ReferenceResolver,
    actions: list[PostConversationAction],
) -> tuple[str, ...]:
    """Runs the actions in order and returns what went wrong. Nothing here is raised: an
    approval that the agent never created is a failure of the agent, found by the grader."""
    policy = PolicyEngine(rc.clock)
    problems = []
    for position, action in enumerate(actions, 1):
        label = f"post action {position} ({action.actor} {action.action})"
        where = resolver.resolve_where(dict(action.where))
        found = rows_matching(
            capture(owner_engine, ["approval_requests"])["approval_requests"], where
        )
        if len(found) != 1:
            problems.append(f"{label}: {len(found)} approval request(s) match, expected 1")
            continue
        problem = _decide(rc, owner_engine, policy, action, found[0]["id"], position)
        if problem:
            problems.append(f"{label}: {problem}")
    return tuple(problems)


def _decide(
    rc: RunContext,
    owner_engine: Engine,
    policy: PolicyEngine,
    action: PostConversationAction,
    approval_id: int,
    position: int,
) -> str | None:
    context = _actor_context(rc, owner_engine, action.actor, position)
    with rc.session_factory() as session:
        try:
            result = approvals.decide(
                session,
                context,
                approval_id,
                approve=action.action == "approve",
                note=None,
                policy=policy,
                clock=rc.clock,
            )
        except DomainError as error:
            session.rollback()
            return f"refused with {error.code}"
        session.commit()
    return None if result.ok else f"denied: {result.decision.reason}"


def _actor_context(
    rc: RunContext, owner_engine: Engine, employee_code: str, position: int
) -> ActionContext:
    with owner_engine.connect() as connection:
        actor = connection.execute(text(_ACTOR), {"code": employee_code}).one()
    return ActionContext(
        channel="portal",
        actor_employee_id=actor.id,
        authenticated_employee_id=actor.id,
        identity_level="authenticated",
        department_code=actor.department,
        role=actor.role,
        policy_mode=rc.settings.policy_mode,
        request_id=f"eval:post-action:{position}",
    )
