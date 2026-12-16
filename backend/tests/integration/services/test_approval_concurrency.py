from concurrent.futures import ThreadPoolExecutor

from access_rows import (
    agent_login_ctx,
    approvals_of,
    build_access_world,
    conversation_for,
    memberships_of,
    portal_ctx,
)
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session
from ticket_rows import all_tickets

from helpdesk.models.audit import AuditLog
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import access, approvals

WORKERS = 6
WHY = "Cần xem hợp đồng để chuẩn bị báo giá cho khách."


def run_in_parallel(app_engine: Engine, job) -> list:
    def one(index: int):
        with Session(app_engine) as db:
            value = job(db, index)
            db.commit()
            return value

    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(one, range(WORKERS)))


def request(db, clock, aw, conversation):
    return access.request_access(
        db,
        agent_login_ctx(aw.alice, conversation),
        resource_code="KD-HOPDONG",
        justification=WHY,
        policy=PolicyEngine(clock),
        clock=clock,
    )


def test_parallel_identical_requests_create_one_approval_and_one_ticket(
    owner_session, app_engine, frozen_clock
):
    aw = build_access_world(owner_session)
    conversation = conversation_for(owner_session, aw.alice)

    results = run_in_parallel(
        app_engine, lambda db, _: request(db, frozen_clock, aw, conversation).data["result"]
    )

    assert sorted(results).count("pending_approval") == 1
    assert results.count("already_pending") == WORKERS - 1
    assert len(approvals_of(owner_session)) == 1
    assert len(all_tickets(owner_session)) == 1


def test_parallel_requests_from_several_conversations_still_create_one_approval(
    owner_session, app_engine, frozen_clock
):
    aw = build_access_world(owner_session)
    conversations = [conversation_for(owner_session, aw.alice, f"c-{n}") for n in range(WORKERS)]

    run_in_parallel(
        app_engine, lambda db, index: request(db, frozen_clock, aw, conversations[index])
    )

    assert len(approvals_of(owner_session)) == 1
    assert len(all_tickets(owner_session)) == 1


def test_two_clicks_on_approve_execute_the_request_once(owner_session, app_engine, frozen_clock):
    aw = build_access_world(owner_session)
    conversation = conversation_for(owner_session, aw.alice)
    with Session(app_engine) as db:
        request(db, frozen_clock, aw, conversation)
        db.commit()
    (approval,) = approvals_of(owner_session)

    def click(db, _):
        return approvals.decide(
            db,
            portal_ctx(aw.owner),
            approval.id,
            approve=True,
            note=None,
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        ).decision.reason

    reasons = run_in_parallel(app_engine, click)

    assert reasons.count("approval_not_pending") == WORKERS - 1
    assert len(memberships_of(owner_session, aw.alice)) == 1
    executed = owner_session.execute(
        select(func.count()).select_from(AuditLog).where(AuditLog.action == "approval.execute")
    ).scalar_one()
    assert executed == 1
    assert approvals_of(owner_session)[0].status == "executed"
