from concurrent.futures import ThreadPoolExecutor

from access_rows import agent_login_ctx, approvals_of, conversation_for, portal_ctx
from catalog_rows import build_catalog_world, catalog_requests_of
from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session
from ticket_rows import all_tickets

from helpdesk.models.audit import AuditLog
from helpdesk.models.itsm import ApprovalRequest
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import approvals, catalog

WORKERS = 6
WHY = "Cần để làm việc với khách hàng."


def run_in_parallel(app_engine: Engine, job) -> list:
    def one(index: int):
        with Session(app_engine) as db:
            value = job(db, index)
            db.commit()
            return value

    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(one, range(WORKERS)))


def request(db, clock, world, conversation, code):
    return catalog.request_item(
        db,
        agent_login_ctx(world.alice, conversation),
        item_code=code,
        justification=WHY,
        policy=PolicyEngine(clock),
        clock=clock,
    )


def test_parallel_identical_requests_create_one_request_approval_and_ticket(
    owner_session, app_engine, frozen_clock
):
    world = build_catalog_world(owner_session)
    conversation = conversation_for(owner_session, world.alice)

    results = run_in_parallel(
        app_engine,
        lambda db, _: request(db, frozen_clock, world, conversation, "SW-PAID").data["result"],
    )

    assert results.count("pending_approval") == 1
    assert results.count("already_pending") == WORKERS - 1
    assert len(catalog_requests_of(owner_session)) == 1
    assert len(approvals_of(owner_session)) == 1 and len(all_tickets(owner_session)) == 1


def test_parallel_queued_requests_create_one_request(owner_session, app_engine, frozen_clock):
    world = build_catalog_world(owner_session)
    conversation = conversation_for(owner_session, world.alice)

    results = run_in_parallel(
        app_engine,
        lambda db, _: request(db, frozen_clock, world, conversation, "SW-FREE").data["result"],
    )

    assert results.count("queued") == 1
    assert results.count("already_queued") == WORKERS - 1
    assert len(catalog_requests_of(owner_session)) == 1


def test_parallel_requests_for_two_devices_of_one_group_let_one_through(
    owner_session, app_engine, frozen_clock
):
    world = build_catalog_world(owner_session)
    conversations = [conversation_for(owner_session, world.alice, f"c-{n}") for n in range(2)]
    codes = ["HW-HEADSET", "HW-HEADSET-2"]

    run_in_parallel_two = ThreadPoolExecutor(2)

    def one(index: int):
        with Session(app_engine) as db:
            value = request(db, frozen_clock, world, conversations[index], codes[index])
            db.commit()
            return value.decision.outcome

    outcomes = sorted(run_in_parallel_two.map(one, range(2)))
    run_in_parallel_two.shutdown()

    assert outcomes == ["allow", "denied"]
    assert len(catalog_requests_of(owner_session)) == 1


def test_two_clicks_on_approve_queue_the_request_once(owner_session, app_engine, frozen_clock):
    world = build_catalog_world(owner_session)
    conversation = conversation_for(owner_session, world.alice)
    with Session(app_engine) as db:
        request(db, frozen_clock, world, conversation, "SW-PAID")
        db.commit()
    (approval,) = approvals_of(owner_session)

    def click(db, _):
        return approvals.decide(
            db,
            portal_ctx(world.bob),
            approval.id,
            approve=True,
            note=None,
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        ).decision.reason

    reasons = run_in_parallel(app_engine, click)

    assert reasons.count("approval_not_pending") == WORKERS - 1
    assert approvals_of(owner_session)[0].status == "executed"
    assert catalog_requests_of(owner_session)[0].status == "queued"
    assert _executions(owner_session) == 1


def test_parallel_executions_of_an_approved_request_run_once(
    owner_session, app_engine, frozen_clock
):
    world = build_catalog_world(owner_session)
    conversation = conversation_for(owner_session, world.alice)
    with Session(app_engine) as db:
        request(db, frozen_clock, world, conversation, "SW-PAID")
        db.commit()
    (approval,) = approvals_of(owner_session)
    owner_session.execute(
        update(ApprovalRequest).where(ApprovalRequest.id == approval.id).values(status="approved")
    )
    owner_session.commit()

    def execute(db, _):
        ctx = ActionContext(channel="system")
        return approvals.execute(
            db, ctx, approval.id, policy=PolicyEngine(frozen_clock), clock=frozen_clock
        ).decision.outcome

    outcomes = run_in_parallel(app_engine, execute)

    assert outcomes.count("allow") == 1
    assert outcomes.count("denied") == WORKERS - 1
    assert _executions(owner_session) == 1
    assert catalog_requests_of(owner_session)[0].status == "queued"
    assert all_tickets(owner_session)[0].status == "triaged"


def _executions(session) -> int:
    session.expire_all()
    return session.execute(
        select(func.count())
        .select_from(AuditLog)
        .where(AuditLog.action == "approval.execute", AuditLog.outcome == "success")
    ).scalar_one()
