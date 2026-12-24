from datetime import timedelta

from company_rows import START, add_conversation, build_world
from sqlalchemy.orm import Session

from helpdesk.models.audit import AuditLog
from helpdesk.models.org import OtpChallenge
from helpdesk.services.state_view import SqlStateView

SINCE = START - timedelta(hours=24)


def challenge(
    session: Session, conv_id: int, *, created_at=START, employee_id=None, **kw
) -> OtpChallenge:
    values = {
        "employee_id": employee_id,
        "conversation_id": conv_id,
        "code_hash": "h",
        "source_key": "src",
        "expires_at": START + timedelta(minutes=5),
        "created_at": created_at,
    }
    row = OtpChallenge(**{**values, **kw})
    session.add(row)
    session.commit()
    return row


def success(session: Session, employee_id: int, **kw) -> None:
    values = {
        "ts": START,
        "actor_type": "agent",
        "channel": "agent",
        "action": "account.unlock",
        "target_type": "employee",
        "target_id": employee_id,
        "outcome": "success",
        "policy_mode": "enforce",
    }
    session.add(AuditLog(**{**values, **kw}))
    session.commit()


def test_codes_sent_counts_decoys_for_conversation_and_source_but_not_employee(
    owner_session, session
):
    world = build_world(owner_session)
    conv = add_conversation(owner_session)
    other = add_conversation(owner_session, "c-2")
    challenge(owner_session, conv.id, employee_id=world.alice.id)
    challenge(owner_session, conv.id)  # decoy: no such employee
    challenge(owner_session, other.id, source_key="elsewhere")
    view = SqlStateView(session)

    assert view.otp_sent_in_conversation(conv.id) == 2
    assert view.otp_sent_by_source("src", SINCE) == 2
    assert view.otp_sent_to_employee(world.alice.id, SINCE) == 1


def test_window_start_is_inclusive(owner_session, session):
    world = build_world(owner_session)
    conv = add_conversation(owner_session)
    challenge(owner_session, conv.id, employee_id=world.alice.id, created_at=SINCE, attempts=2)
    challenge(
        owner_session,
        conv.id,
        employee_id=world.alice.id,
        created_at=SINCE - timedelta(microseconds=1),
        attempts=4,
    )
    view = SqlStateView(session)

    assert view.otp_sent_by_source("src", SINCE) == 1
    assert view.otp_sent_to_employee(world.alice.id, SINCE) == 1
    assert view.otp_failures_by_source("src", SINCE) == 2


def test_failures_sum_attempts_and_owner_failures_only_count_the_owner(owner_session, session):
    world = build_world(owner_session)
    conv = add_conversation(owner_session)
    challenge(owner_session, conv.id, employee_id=world.alice.id, attempts=2)
    challenge(
        owner_session, conv.id, employee_id=world.alice.id, attempts=3, initiated_by_owner=True
    )
    challenge(owner_session, conv.id, attempts=1)  # decoy still burns the source quota
    view = SqlStateView(session)

    assert view.otp_failures_by_source("src", SINCE) == 6
    assert view.otp_failures_by_owner(world.alice.id, SINCE) == 3
    assert view.otp_failures_by_owner(world.bob.id, SINCE) == 0
    assert view.otp_failures_by_source("unknown", SINCE) == 0


def test_self_service_successes_counts_only_matching_audit_rows(owner_session, session):
    world = build_world(owner_session)
    alice = world.alice.id
    success(owner_session, alice)
    success(owner_session, alice, action="account.reset_password")
    success(owner_session, alice, ts=SINCE)  # boundary is inclusive
    # None of these count:
    success(owner_session, alice, ts=SINCE - timedelta(seconds=1))
    success(owner_session, alice, outcome="denied")
    success(owner_session, alice, channel="portal")
    success(owner_session, alice, action="access.request")
    success(owner_session, alice, target_type="resource")
    success(owner_session, world.bob.id)

    assert SqlStateView(session).self_service_successes(alice, SINCE) == 3
