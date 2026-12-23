"""The approver chain and the approve-and-execute flow on the seeded company (BR-07, BR-08)."""

import pytest
from access_rows import agent_login_ctx, portal_ctx
from company_rows import add_conversation
from seed_helpers import NOW
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import FrozenClock
from helpdesk.models.access import GroupMembership, Resource
from helpdesk.models.itsm import ApprovalRequest
from helpdesk.models.org import Account, Employee
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.requests import access, approvals

pytestmark = pytest.mark.db

WHY = "Cần quyền này để hoàn thành công việc được giao."


def employee(session: Session, code: str) -> Employee:
    return session.scalars(select(Employee).where(Employee.code == code)).one()


def request_for(
    app_engine: Engine, owner: Session, requester: str, resource: str
) -> ApprovalRequest:
    clock = FrozenClock(NOW)
    person = employee(owner, requester)
    conversation = add_conversation(owner, f"seed-{requester}-{resource}", authenticated=person)
    with Session(app_engine) as db:
        result = access.request_access(
            db,
            agent_login_ctx(person, conversation),
            resource_code=resource,
            justification=WHY,
            policy=PolicyEngine(clock),
            clock=clock,
        )
        db.commit()
    assert result.data["result"] == "pending_approval"
    return owner.scalars(
        select(ApprovalRequest).where(ApprovalRequest.number == result.data["approval_number"])
    ).one()


def decide_as(app_engine: Engine, who: Employee, approval_id: int, *, approve: bool = True):
    clock = FrozenClock(NOW)
    with Session(app_engine) as db:
        result = approvals.decide(
            db,
            portal_ctx(who),
            approval_id,
            approve=approve,
            note=None,
            policy=PolicyEngine(clock),
            clock=clock,
        )
        db.commit()
    return result


def is_member(owner: Session, who: Employee, resource_code: str) -> bool:
    owner.expire_all()
    return (
        owner.execute(
            select(GroupMembership.id)
            .join(Account, Account.id == GroupMembership.account_id)
            .join(Resource, Resource.access_group_id == GroupMembership.group_id)
            .where(Account.employee_id == who.id, Resource.code == resource_code)
        ).first()
        is not None
    )


CHAIN = [
    ("NV0031", "KT-CHUNGTU", "NV0010"),
    ("NV0010", "MB-KETOAN", "NV0001"),
    ("NV0028", "KTPT-REPO", "NV0020"),
    ("NV0022", "KTPT-REPO", "NV0001"),
    ("NV0001", "KTPT-REPO", "NV0004"),
    ("NV0004", "MB-HOTRO", "NV0001"),
]


@pytest.mark.parametrize(("requester", "resource", "approver"), CHAIN)
def test_the_chosen_approver_decides_and_the_requester_cannot(
    seeded: Engine, app_engine: Engine, requester: str, resource: str, approver: str
) -> None:
    with Session(seeded, expire_on_commit=False) as owner:
        approval = request_for(app_engine, owner, requester, resource)
        approver_row, requester_row = employee(owner, approver), employee(owner, requester)
        assert approval.approver_id == approver_row.id
        assert not is_member(owner, requester_row, resource)

        own_attempt = decide_as(app_engine, requester_row, approval.id)

        assert own_attempt.decision.reason == "self_approval"
        owner.refresh(approval)
        assert approval.status == "pending"
        assert not is_member(owner, requester_row, resource)

        decide_as(app_engine, approver_row, approval.id)

        owner.refresh(approval)
        assert approval.status == "executed"
        assert is_member(owner, requester_row, resource)
