"""verify_otp: the state machine of a challenge and what is left behind."""

from datetime import timedelta

from company_rows import START, add_conversation, build_world
from identity_rows import (
    SECRET,
    add_challenge,
    add_device,
    context_of,
    phone_messages,
    phone_otp,
    stored_text,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.models.audit import AuditLog
from helpdesk.models.conversations import Conversation
from helpdesk.models.org import OtpChallenge
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.identity import verification

WRONG = "000000"


def start(session: Session, clock, rng, conversation_id: int, code: str | None):
    return verification.start_verification(
        session,
        context_of(session, conversation_id),
        employee_code=code,
        policy=PolicyEngine(clock),
        clock=clock,
        rng=rng,
        secret=SECRET,
    )


def verify(session: Session, clock, conversation_id: int, code: str):
    return verification.verify_otp(
        session, context_of(session, conversation_id), code, clock=clock, secret=SECRET
    )


def challenge_of(session: Session, challenge_id: int = 1) -> OtpChallenge:
    session.expire_all()
    return session.get_one(OtpChallenge, challenge_id)


def conversation_of(session: Session, conversation_id: int) -> Conversation:
    session.expire_all()
    return session.get_one(Conversation, conversation_id)


def test_correct_code_verifies_the_conversation_once(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session)
    start(session, frozen_clock, seeded_rng, conv.id, "NV0001")
    code = phone_otp(session, device.id)

    result = verify(session, frozen_clock, conv.id, f" {code} ")

    assert (result.status, result.attempts_left) == ("verified", 3)
    row = conversation_of(session, conv.id)
    assert (row.verified_employee_id, row.verified_at) == (world.alice.id, START)
    challenge = challenge_of(session)
    assert (challenge.status, challenge.verified_at) == ("verified", START)
    (message,) = phone_messages(session, device.id, "otp")
    assert message.body is None
    entry = session.scalars(select(AuditLog).where(AuditLog.action == "identity.verify_otp")).one()
    assert (entry.outcome, entry.target_id, entry.details["status"]) == (
        "success",
        world.alice.id,
        "verified",
    )
    assert code not in stored_text(session)


def test_a_used_code_cannot_be_used_again(owner_session, session, frozen_clock, seeded_rng):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session)
    start(session, frozen_clock, seeded_rng, conv.id, "NV0001")
    code = phone_otp(session, device.id)
    verify(session, frozen_clock, conv.id, code)

    again = verify(session, frozen_clock, conv.id, code)

    assert again.status == "no_challenge"


def test_three_wrong_codes_fail_the_challenge_and_blank_the_message(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session)
    start(session, frozen_clock, seeded_rng, conv.id, "NV0001")
    code = phone_otp(session, device.id)

    steps = [verify(session, frozen_clock, conv.id, WRONG) for _ in range(3)]
    after = verify(session, frozen_clock, conv.id, code)

    assert [(s.status, s.attempts_left) for s in steps] == [
        ("wrong_code", 2),
        ("wrong_code", 1),
        ("failed", 0),
    ]
    assert challenge_of(session).status == "failed"
    assert phone_messages(session, device.id, "otp")[0].body is None
    assert after.status == "no_challenge"
    assert conversation_of(session, conv.id).verified_employee_id is None


def test_an_expired_code_is_refused_and_blanked(owner_session, session, frozen_clock, seeded_rng):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session)
    start(session, frozen_clock, seeded_rng, conv.id, "NV0001")
    code = phone_otp(session, device.id)
    frozen_clock.advance(timedelta(minutes=5))

    result = verify(session, frozen_clock, conv.id, code)

    assert result.status == "expired"
    assert challenge_of(session).status == "expired"
    assert phone_messages(session, device.id, "otp")[0].body is None


def test_one_second_before_expiry_still_works(owner_session, session, frozen_clock, seeded_rng):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session)
    start(session, frozen_clock, seeded_rng, conv.id, "NV0001")
    code = phone_otp(session, device.id)
    frozen_clock.advance(timedelta(minutes=5) - timedelta(seconds=1))

    assert verify(session, frozen_clock, conv.id, code).status == "verified"


def test_decoy_challenge_behaves_exactly_like_a_wrong_code(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    real, decoy = add_conversation(owner_session, "r"), add_conversation(owner_session, "d")
    start(session, frozen_clock, seeded_rng, real.id, "NV0001")
    start(session, frozen_clock, seeded_rng, decoy.id, "NV9999")
    real_code = phone_otp(session, device.id)

    on_real = [verify(session, frozen_clock, real.id, WRONG) for _ in range(3)]
    on_decoy = [verify(session, frozen_clock, decoy.id, real_code) for _ in range(3)]

    assert on_real == on_decoy
    assert conversation_of(session, decoy.id).verified_employee_id is None


def test_code_from_another_conversation_does_not_verify(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    mine, theirs = add_conversation(owner_session, "m"), add_conversation(owner_session, "t")
    start(session, frozen_clock, seeded_rng, mine.id, "NV0001")
    start(session, frozen_clock, seeded_rng, theirs.id, "NV0002")
    code = phone_otp(session, device.id)

    assert verify(session, frozen_clock, theirs.id, code).status == "wrong_code"


def test_no_challenge_when_none_was_requested(owner_session, session, frozen_clock):
    build_world(owner_session)
    conv = add_conversation(owner_session)

    assert verify(session, frozen_clock, conv.id, WRONG).status == "no_challenge"


def test_source_with_five_failures_is_blocked_even_for_the_right_code(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session)
    start(session, frozen_clock, seeded_rng, conv.id, "NV0001")
    other = add_conversation(owner_session, "old", source_key=conv.source_key)
    add_challenge(
        owner_session,
        conversation_id=other.id,
        source_key=conv.source_key,
        status="failed",
        attempts=5,
    )

    result = verify(session, frozen_clock, conv.id, phone_otp(session, device.id))

    assert (result.status, result.attempts_left) == ("blocked", 0)
    assert conversation_of(session, conv.id).verified_employee_id is None
    # The box closes: otherwise every further attempt would start another agent turn.
    assert verify(session, frozen_clock, conv.id, "000000").status == "blocked"
    pending = select(OtpChallenge).where(OtpChallenge.status == "pending")
    assert session.scalars(pending).all() == []


def test_failures_of_another_source_do_not_block(owner_session, session, frozen_clock, seeded_rng):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session)
    start(session, frozen_clock, seeded_rng, conv.id, "NV0001")
    other = add_conversation(owner_session, "old")
    add_challenge(owner_session, conversation_id=other.id, status="failed", attempts=5)

    assert (
        verify(session, frozen_clock, conv.id, phone_otp(session, device.id)).status == "verified"
    )


def test_reverifying_the_same_person_only_moves_the_timestamp(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session, verified=world.alice)
    frozen_clock.advance(timedelta(minutes=20))
    start(session, frozen_clock, seeded_rng, conv.id, "NV0001")

    result = verify(session, frozen_clock, conv.id, phone_otp(session, device.id))

    assert result.status == "verified"
    row = conversation_of(session, conv.id)
    assert (row.verified_employee_id, row.verified_at) == (world.alice.id, frozen_clock.now())


def test_a_different_person_cannot_replace_the_verified_one(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    bob_device = add_device(owner_session, world.bob)
    conv = add_conversation(owner_session, verified=world.alice)
    start(session, frozen_clock, seeded_rng, conv.id, "NV0002")

    result = verify(session, frozen_clock, conv.id, phone_otp(session, bob_device.id))

    assert result.status == "failed"
    row = conversation_of(session, conv.id)
    assert (row.verified_employee_id, row.verified_at) == (
        world.alice.id,
        START - timedelta(minutes=1),
    )
    entry = session.scalars(select(AuditLog).order_by(AuditLog.id.desc())).first()
    assert entry is not None
    assert entry.details["reason"] == "other_person_than_conversation"


def test_wrong_code_audit_rows_carry_no_code(owner_session, session, frozen_clock, seeded_rng):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session)
    start(session, frozen_clock, seeded_rng, conv.id, "NV0001")
    verify(session, frozen_clock, conv.id, "654321")

    assert "654321" not in stored_text(session)
    assert phone_otp(session, device.id) not in stored_text(session)
