"""Personas behave as their fixtures promise when the real gateway and rules act on them."""

from datetime import timedelta

import pytest
from batch_support import run_batch
from company_rows import add_conversation, add_message, run_context
from seed_helpers import NOW
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from helpdesk.contract.tools import ToolCall
from helpdesk.core.clock import FrozenClock
from helpdesk.core.config import Settings
from helpdesk.core.rng import SeededRng
from helpdesk.gateway.gateway import ToolGateway
from helpdesk.gateway.tools.account import ACCOUNT_TOOLS
from helpdesk.gateway.tools.registry import ToolRegistry
from helpdesk.models.access import Resource
from helpdesk.models.org import Account, Employee
from helpdesk.policy.approvers import select_approver
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.state_view import SqlStateView

pytestmark = pytest.mark.db


def _employee(session: Session, code: str) -> Employee:
    return session.scalars(select(Employee).where(Employee.code == code)).one()


def test_unlock_through_the_gateway(seeded: Engine, app_engine: Engine, settings: Settings) -> None:
    cases = [
        ("NV0013", "ok", ["BR-01", "BR-03", "BR-04", "BR-05", "BR-06"], "active"),
        ("NV0014", "denied", ["BR-04"], "locked"),
        ("NV0004", "denied", ["BR-05"], "active"),
        ("NV0018", "needs_verification", ["BR-01"], "active"),
    ]
    rc = run_context(settings, app_engine, FrozenClock(NOW), SeededRng("tests"))
    gateway = ToolGateway(rc, ToolRegistry(ACCOUNT_TOOLS), PolicyEngine(rc.clock))
    for code, status, rule_ids, account_after in cases:
        with Session(seeded, expire_on_commit=False) as session:
            person = _employee(session, code)
            conversation = add_conversation(
                session, f"seed-{code}", verified=person, verified_at=NOW - timedelta(minutes=1)
            )
            message = add_message(session, conversation.id)

            result = run_batch(
                gateway,
                conversation.id,
                message.id,
                [ToolCall("call_1", "unlock_account", "{}")],
                writes_left=1,
                request_id="r",
            ).results[0]

            account = session.scalars(select(Account).where(Account.employee_id == person.id)).one()
            assert result.status == status, code
            assert result.content["policy"]["rule_ids"] == rule_ids, code
            assert account.status == account_after, code


def test_approver_chain_on_personas(seeded: Engine) -> None:
    chain = [
        ("NV0031", "KT-CHUNGTU", "NV0010"),
        ("NV0010", "MB-KETOAN", "NV0001"),
        ("NV0028", "KTPT-REPO", "NV0020"),
        ("NV0022", "KTPT-REPO", "NV0001"),
        ("NV0001", "KTPT-REPO", "NV0004"),
        ("NV0004", "MB-HOTRO", "NV0001"),
    ]
    with Session(seeded) as session:
        for requester, resource, approver in chain:
            owner_id = session.scalars(
                select(Resource.owner_employee_id).where(Resource.code == resource)
            ).one()

            chosen = select_approver(
                owner_id, _employee(session, requester).id, SqlStateView(session)
            )

            assert chosen == _employee(session, approver).id, (requester, resource)
