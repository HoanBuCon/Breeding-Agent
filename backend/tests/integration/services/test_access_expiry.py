"""FR-ACCESS-05: approved access to a sensitive resource runs out after 90 days."""

from datetime import timedelta

import pytest
from access_rows import agent_login_ctx, approvals_of, conversation_for, portal_ctx
from people_rows import ALICE_GROUPS, build_people_world, groups_of
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from helpdesk.core.errors import ForbiddenError
from helpdesk.models.access import Group, GroupMembership
from helpdesk.models.audit import AuditLog
from helpdesk.models.integration import IntegrationState
from helpdesk.models.org import Account, Employee
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.requests import access, access_expiry, approvals


@pytest.fixture
def pw(owner_session):
    return build_people_world(owner_session)


def approved(code, pw, app_engine, owner_session, clock) -> None:
    conversation = conversation_for(owner_session, pw.alice, public_id=f"c-{code}")
    owner_session.commit()
    rules = {"policy": PolicyEngine(clock), "clock": clock}
    with Session(app_engine) as session, session.begin():
        access.request_access(
            session,
            agent_login_ctx(pw.alice, conversation),
            resource_code=code,
            justification="Cần cho công việc",
            **rules,
        )
    approval = approvals_of(owner_session)[-1]
    approver = owner_session.get_one(Employee, approval.approver_id)
    with Session(app_engine) as session, session.begin():
        assert approvals.decide(
            session, portal_ctx(approver), approval.id, approve=True, note=None, **rules
        ).ok


def expiry_of(session, employee, group_code):
    session.expire_all()
    return session.scalars(
        select(GroupMembership.expires_at)
        .join(Group, Group.id == GroupMembership.group_id)
        .join(Account, Account.id == GroupMembership.account_id)
        .where(Account.employee_id == employee.id, Group.code == group_code)
    ).one()


def sweep(app_engine, clock, ctx=None):
    with Session(app_engine) as session, session.begin():
        return access_expiry.expire_access(
            session,
            ctx or ActionContext(channel="system"),
            policy=PolicyEngine(clock),
            clock=clock,
        )


def test_only_sensitive_access_gets_a_limit_and_is_removed_once_it_passed(
    pw, app_engine, owner_session, frozen_clock
):
    approved("KD-HOPDONG", pw, app_engine, owner_session, frozen_clock)  # sensitive
    approved("KD-REPO", pw, app_engine, owner_session, frozen_clock)  # other department only

    limit = frozen_clock.now() + timedelta(days=90)
    assert expiry_of(owner_session, pw.alice, "GRP-RES-KD-HOPDONG") == limit
    assert expiry_of(owner_session, pw.alice, "GRP-RES-KD-REPO") is None

    frozen_clock.advance(timedelta(days=90, seconds=-1))
    assert sweep(app_engine, frozen_clock).data["revoked"] == []
    frozen_clock.advance(timedelta(seconds=1))
    assert sweep(app_engine, frozen_clock).data["revoked"] == ["NV0001:KD-HOPDONG"]

    assert groups_of(owner_session, pw.alice) == sorted([*ALICE_GROUPS, "GRP-RES-KD-REPO"])
    (row,) = owner_session.scalars(select(AuditLog).where(AuditLog.action == "access.expire"))
    assert (row.actor_type, row.outcome) == ("system", "success")


def test_nobody_but_the_system_removes_expired_access(pw, app_engine, frozen_clock):
    with pytest.raises(ForbiddenError):
        sweep(app_engine, frozen_clock, portal_ctx(pw.carol))


def test_with_an_external_account_system_it_is_only_reported(
    pw, app_engine, owner_session, frozen_clock
):
    approved("KD-HOPDONG", pw, app_engine, owner_session, frozen_clock)
    owner_session.execute(update(IntegrationState).values(identity_provider="keycloak"))
    owner_session.commit()
    frozen_clock.advance(timedelta(days=91))

    result = sweep(app_engine, frozen_clock)

    assert (result.data["overdue"], result.data["revoked"]) == (["NV0001:KD-HOPDONG"], [])
    assert "GRP-RES-KD-HOPDONG" in groups_of(owner_session, pw.alice)
