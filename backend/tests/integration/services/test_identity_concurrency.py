"""Quotas hold when conversations of one source, or codes for one employee, race."""

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from company_rows import add_conversation, build_world
from identity_rows import SECRET, add_device, context_of, phone_messages
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import FrozenClock
from helpdesk.core.rng import SeededRng
from helpdesk.models.org import OtpChallenge
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.identity import verification

PARALLEL = 6


def race(engine: Engine, clock: FrozenClock, calls: list[tuple[int, str]]) -> list[str]:
    """Run start_verification for (conversation, code) pairs at the same moment, each in its
    own transaction. Returns the decision outcome of each."""
    barrier = threading.Barrier(len(calls))

    def work(conversation_id: int, code: str) -> str:
        with Session(engine) as session:
            ctx = context_of(session, conversation_id)
            barrier.wait()
            result = verification.start_verification(
                session,
                ctx,
                employee_code=code,
                policy=PolicyEngine(clock),
                clock=clock,
                rng=SeededRng(f"race-{conversation_id}"),
                secret=SECRET,
            )
            session.commit()
            return f"{result.decision.outcome}:{result.decision.reason}"

    with ThreadPoolExecutor(len(calls)) as pool:
        futures = [pool.submit(work, cid, code) for cid, code in calls]
        return [future.result(timeout=60) for future in futures]


def count(owner_session: Session, *conditions: Callable | object) -> int:
    owner_session.expire_all()
    query = select(func.count()).select_from(OtpChallenge).where(*conditions)  # type: ignore[arg-type]
    return owner_session.scalar(query) or 0


def test_one_source_cannot_exceed_its_code_limit_with_parallel_conversations(
    owner_session, app_engine, frozen_clock
):
    build_world(owner_session)
    conversations = [
        add_conversation(owner_session, f"c{i}", source_key="shared") for i in range(PARALLEL)
    ]

    outcomes = race(app_engine, frozen_clock, [(c.id, "NV9999") for c in conversations])

    assert sorted(outcomes) == ["allow:within_limits"] * 3 + ["denied:source_otp_limit"] * 3
    assert count(owner_session, OtpChallenge.source_key == "shared") == 3


def test_one_employee_cannot_be_flooded_by_parallel_sources(
    owner_session, app_engine, frozen_clock
):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conversations = [add_conversation(owner_session, f"c{i}") for i in range(PARALLEL)]

    outcomes = race(app_engine, frozen_clock, [(c.id, "NV0001") for c in conversations])

    assert set(outcomes) == {"allow:within_limits"}  # the stranger sees one answer for all
    assert count(owner_session, OtpChallenge.employee_id == world.alice.id) == 3
    assert count(owner_session, OtpChallenge.employee_id.is_(None)) == PARALLEL - 3
    with Session(app_engine) as reader:
        assert len(phone_messages(reader, device.id, "otp")) == 3
