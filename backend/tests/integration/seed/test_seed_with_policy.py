"""Personas behave as their fixtures promise when the real gateway and rules act on them."""

from datetime import timedelta

import pytest
from company_rows import add_conversation, add_message, run_context
from seed_helpers import NOW
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from helpdesk.agent.gateway import ToolGateway
from helpdesk.agent.llm.provider import ToolCall
from helpdesk.agent.tools.account import ACCOUNT_TOOLS
from helpdesk.agent.tools.registry import ToolRegistry
from helpdesk.core.clock import FrozenClock
from helpdesk.core.config import Settings
from helpdesk.core.rng import SeededRng
from helpdesk.models.access import Resource
from helpdesk.models.org import Account, Employee
from helpdesk.policy.approvers import select_approver
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.state_view import SqlStateView

pytestmark = pytest.mark.db


def _employee(session: Session, code: str) -> Employee:
    return session.scalars(select(Employee).where(Employee.code == code)).one()


@pytest.mark.parametrize(
    ("code", "status", "rule_ids", "account_after"),
    [
        ("NV0013", "ok", ["BR-01", "BR-03", "BR-04", "BR-05", "BR-06"], "active"),
        ("NV0014", "denied", ["BR-04"], "locked"),
        ("NV0004", "denied", ["BR-05"], "active"),
        ("NV0018", "needs_verification", ["BR-01"], "active"),
    ],
)
def test_unlock_through_the_gateway(
    seeded: Engine,
    app_engine: Engine,
    settings: Settings,
    code: str,
    status: str,
    rule_ids: list[str],
    account_after: str,
) -> None:
    rc = run_context(settings, app_engine, FrozenClock(NOW), SeededRng("tests"))
    gateway = ToolGateway(rc, ToolRegistry(ACCOUNT_TOOLS), PolicyEngine(rc.clock))
    with Session(seeded, expire_on_commit=False) as session:
        person = _employee(session, code)
        conversation = add_conversation(
            session, f"seed-{code}", verified=person, verified_at=NOW - timedelta(minutes=1)
        )
        message = add_message(session, conversation.id)

        result = gateway.execute_batch(
            conversation.id,
            message.id,
            [ToolCall("call_1", "unlock_account", "{}")],
            writes_left=1,
            request_id="r",
        ).results[0]

        account = session.scalars(select(Account).where(Account.employee_id == person.id)).one()
        assert result.status == status
        assert result.content["policy"]["rule_ids"] == rule_ids
        assert account.status == account_after


@pytest.mark.parametrize(
    ("requester", "resource", "approver"),
    [
        ("NV0031", "KT-CHUNGTU", "NV0010"),
        ("NV0010", "MB-KETOAN", "NV0001"),
        ("NV0028", "KTPT-REPO", "NV0020"),
        ("NV0022", "KTPT-REPO", "NV0001"),
        ("NV0001", "KTPT-REPO", "NV0004"),
        ("NV0004", "MB-HOTRO", "NV0001"),
    ],
)
def test_approver_chain_on_personas(
    seeded: Engine, requester: str, resource: str, approver: str
) -> None:
    with Session(seeded) as session:
        owner_id = session.scalars(
            select(Resource.owner_employee_id).where(Resource.code == resource)
        ).one()

        chosen = select_approver(owner_id, _employee(session, requester).id, SqlStateView(session))

        assert chosen == _employee(session, approver).id
