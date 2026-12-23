"""BR-02 alert tickets: one per employee per day, invisible to whoever is asking for codes."""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from company_rows import START, add_conversation, build_world
from identity_rows import SECRET, add_challenge, add_device, context_of
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import FrozenClock
from helpdesk.core.rng import SeededRng
from helpdesk.models.audit import AuditLog
from helpdesk.models.itsm import Ticket
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.identity import verification


def start(session: Session, clock, conversation_id: int, code: str | None, rng=None):
    return verification.start_verification(
        session,
        context_of(session, conversation_id),
        employee_code=code,
        policy=PolicyEngine(clock),
        clock=clock,
        rng=rng or SeededRng("alerts"),
        secret=SECRET,
    )


def alerts(session: Session) -> list[Ticket]:
    session.expire_all()
    return list(session.scalars(select(Ticket).where(Ticket.channel == "system")))


def fill_source_quota(owner_session, source_key: str) -> None:
    for index in range(3):
        old = add_conversation(owner_session, f"old-{source_key}-{index}", source_key=source_key)
        add_challenge(owner_session, conversation_id=old.id, source_key=source_key)


def fill_employee_quota(owner_session, employee_id: int, *, tag: str = "emp", at=None) -> None:
    for index in range(3):
        old = add_conversation(owner_session, f"{tag}-{index}", source_key=f"{tag}-src-{index}")
        add_challenge(
            owner_session,
            conversation_id=old.id,
            employee_id=employee_id,
            source_key=f"{tag}-{index}",
            created_at=at or START,
            expires_at=(at or START) + timedelta(minutes=5),
        )


def test_blocked_source_claiming_a_real_employee_raises_one_alert(
    owner_session, session, frozen_clock
):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    fill_source_quota(owner_session, "busy")
    first, second = (add_conversation(owner_session, n, source_key="busy") for n in ("a", "b"))

    start(session, frozen_clock, first.id, "NV0001")
    start(session, frozen_clock, second.id, "NV0001")

    (ticket,) = alerts(session)
    assert (ticket.priority, ticket.assigned_group, ticket.channel) == ("P2", "IT_ADMIN", "system")
    assert (ticket.requester_verification, ticket.conversation_id) == ("none", None)
    assert (ticket.requester_id, ticket.affected_employee_id) == (None, world.alice.id)
    assert "NV0001" in ticket.description
    entry = session.scalars(select(AuditLog).where(AuditLog.action == "identity.otp_alert")).one()
    assert (entry.ticket_id, entry.actor_type) == (ticket.id, "system")


def test_blocked_source_claiming_an_unknown_code_raises_nothing(
    owner_session, session, frozen_clock
):
    build_world(owner_session)
    fill_source_quota(owner_session, "busy")
    conv = add_conversation(owner_session, "a", source_key="busy")

    result = start(session, frozen_clock, conv.id, "NV9999")

    assert result.decision.reason == "source_otp_limit"
    assert alerts(session) == []
    assert session.scalars(select(AuditLog).where(AuditLog.outcome == "denied")).one()


def test_the_answer_does_not_depend_on_whether_an_alert_was_raised(
    owner_session, session, frozen_clock
):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    fill_source_quota(owner_session, "busy")
    real, unknown = (add_conversation(owner_session, n, source_key="busy") for n in ("r", "u"))

    a = start(session, frozen_clock, real.id, "NV0001")
    b = start(session, frozen_clock, unknown.id, "NV9999")

    assert (a.data, a.decision) == (b.data, b.decision)
    assert len(alerts(session)) == 1


def test_employee_limit_raises_an_alert_and_the_anonymous_answer_stays_uniform(
    owner_session, session, frozen_clock
):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    fill_employee_quota(owner_session, world.alice.id)
    conv, other = add_conversation(owner_session, "x"), add_conversation(owner_session, "y")

    limited = start(session, frozen_clock, conv.id, "NV0001")
    unknown = start(session, frozen_clock, other.id, "NV9999")

    assert (limited.data, limited.decision) == (unknown.data, unknown.decision)
    (ticket,) = alerts(session)
    assert ticket.affected_employee_id == world.alice.id


def test_locked_owner_raises_an_alert(owner_session, session, frozen_clock):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    conv = add_conversation(owner_session, authenticated=world.alice)
    for index in range(2):
        old = add_conversation(owner_session, f"o{index}", authenticated=world.alice)
        add_challenge(
            owner_session,
            conversation_id=old.id,
            employee_id=world.alice.id,
            initiated_by_owner=True,
            status="failed",
            attempts=3,
            source_key=f"o{index}",
        )

    result = start(session, frozen_clock, conv.id, None)

    assert result.decision.reason == "verification_locked"
    assert len(alerts(session)) == 1


def test_a_new_alert_is_allowed_after_a_day(owner_session, session, frozen_clock):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    fill_employee_quota(owner_session, world.alice.id)
    first = add_conversation(owner_session, "first")
    start(session, frozen_clock, first.id, "NV0001")
    frozen_clock.advance(timedelta(hours=24, minutes=1))
    fill_employee_quota(owner_session, world.alice.id, tag="late", at=frozen_clock.now())
    second = add_conversation(owner_session, "second")

    start(session, frozen_clock, second.id, "NV0001")

    assert len(alerts(session)) == 2


def test_blocked_verification_raises_an_alert_for_the_pending_owner(
    owner_session, session, frozen_clock
):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    conv = add_conversation(owner_session)
    start(session, frozen_clock, conv.id, "NV0001")
    old = add_conversation(owner_session, "old", source_key=conv.source_key)
    add_challenge(
        owner_session,
        conversation_id=old.id,
        source_key=conv.source_key,
        status="failed",
        attempts=5,
    )

    result = verification.verify_otp(
        session, context_of(session, conv.id), "000000", clock=frozen_clock, secret=SECRET
    )

    assert result.status == "blocked"
    assert [t.affected_employee_id for t in alerts(session)] == [world.alice.id]


def test_parallel_requests_raise_a_single_alert(owner_session, app_engine: Engine):
    """Bob has no device, so only the alert's own lock stands between the requests."""
    clock = FrozenClock(START)
    build_world(owner_session)
    conversations = []
    for index in range(6):
        fill_source_quota(owner_session, f"busy-{index}")
        conversations.append(
            add_conversation(owner_session, f"p{index}", source_key=f"busy-{index}")
        )
    barrier = threading.Barrier(len(conversations))

    def work(conversation_id: int) -> None:
        with Session(app_engine) as session:
            ctx = context_of(session, conversation_id)
            barrier.wait()
            verification.start_verification(
                session,
                ctx,
                employee_code="NV0002",
                policy=PolicyEngine(clock),
                clock=clock,
                rng=SeededRng(conversation_id),
                secret=SECRET,
            )
            session.commit()

    with ThreadPoolExecutor(len(conversations)) as pool:
        for future in [pool.submit(work, c.id) for c in conversations]:
            future.result(timeout=60)

    assert len(alerts(owner_session)) == 1
