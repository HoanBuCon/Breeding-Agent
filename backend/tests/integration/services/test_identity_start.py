"""start_verification: who gets a code, the limits, and why every anonymous answer is alike."""

from datetime import timedelta

import pytest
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
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from helpdesk.core.errors import DomainError
from helpdesk.core.security import verify_hmac_code
from helpdesk.models.audit import AuditLog
from helpdesk.models.conversations import Conversation
from helpdesk.models.org import OtpChallenge
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.identity import verification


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


def challenges(session: Session) -> list[OtpChallenge]:
    session.expire_all()
    return list(session.scalars(select(OtpChallenge).order_by(OtpChallenge.id)))


def test_known_code_sends_the_otp_to_the_registered_device(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session)

    result = start(session, frozen_clock, seeded_rng, conv.id, "NV0001")

    assert result.ok
    (challenge,) = challenges(session)
    assert (challenge.employee_id, challenge.status, challenge.attempts) == (
        world.alice.id,
        "pending",
        0,
    )
    assert challenge.expires_at == START + timedelta(minutes=5)
    assert challenge.source_key == conv.source_key
    assert not challenge.initiated_by_owner
    code = phone_otp(session, device.id)
    assert len(code) == 6
    assert code not in challenge.code_hash
    assert verify_hmac_code(SECRET, code, challenge.code_hash, challenge.id, conv.id)
    body = phone_messages(session, device.id, "otp")[0].body
    assert body is not None
    assert "IT không bao giờ hỏi mã này qua chat hay điện thoại" in body
    assert session.get(Conversation, conv.id).claimed_employee_id == world.alice.id  # type: ignore[union-attr]


def test_the_code_never_reaches_the_result_or_the_audit_log(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session)

    result = start(session, frozen_clock, seeded_rng, conv.id, "NV0001")

    code = phone_otp(session, device.id)
    assert code not in str(result.data) + result.decision.model_dump_json()
    assert code not in stored_text(session)
    (entry,) = session.scalars(select(AuditLog)).all()
    assert (entry.action, entry.outcome, entry.target_id) == (
        "identity.start_verification",
        "success",
        world.alice.id,
    )


def test_logged_in_user_verifies_themselves_whatever_code_is_given(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    bob_device = add_device(owner_session, world.bob)
    conv = add_conversation(owner_session, authenticated=world.alice)

    result = start(session, frozen_clock, seeded_rng, conv.id, "NV0002")

    assert result.ok
    (challenge,) = challenges(session)
    assert (challenge.employee_id, challenge.initiated_by_owner) == (world.alice.id, True)
    assert phone_messages(session, bob_device.id, "otp") == []


def test_logged_in_user_without_a_device_gets_a_clear_error_and_nothing_is_written(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, authenticated=world.alice)

    with pytest.raises(DomainError) as error:
        start(session, frozen_clock, seeded_rng, conv.id, None)

    assert error.value.code == "no_registered_device"
    assert challenges(session) == []


def test_anonymous_caller_must_give_a_code(owner_session, session, frozen_clock, seeded_rng):
    build_world(owner_session)
    conv = add_conversation(owner_session)

    with pytest.raises(DomainError) as error:
        start(session, frozen_clock, seeded_rng, conv.id, "  ")

    assert error.value.code == "employee_code_required"


def test_new_code_replaces_the_pending_one_and_blanks_the_old_message(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session)

    start(session, frozen_clock, seeded_rng, conv.id, "NV0001")
    start(session, frozen_clock, seeded_rng, conv.id, "NV0001")

    first, second = challenges(session)
    assert (first.status, second.status) == ("expired", "pending")
    old, new = phone_messages(session, device.id, "otp")
    assert old.body is None
    assert new.body is not None


def test_a_conversation_gets_at_most_two_codes(owner_session, session, frozen_clock, seeded_rng):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    conv = add_conversation(owner_session)
    start(session, frozen_clock, seeded_rng, conv.id, "NV0001")
    start(session, frozen_clock, seeded_rng, conv.id, "NV0001")

    third = start(session, frozen_clock, seeded_rng, conv.id, "NV0001")

    assert third.decision.outcome == "denied"
    assert third.decision.reason == "conversation_otp_limit"
    assert len(challenges(session)) == 2
    denial = session.scalars(select(AuditLog).where(AuditLog.outcome == "denied")).one()
    assert denial.rule_ids == ["BR-02"]


def decoy_cases(owner_session):
    """Claims that must look exactly like a successful one: unknown, inactive, no device."""
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    world.carol.employment_status = "terminated"
    add_device(owner_session, world.carol)
    return ["NV0001", "NV9999", "NV0003", "NV0002"]


def test_every_anonymous_claim_gets_the_same_answer(
    owner_session, session, frozen_clock, seeded_rng
):
    real, unknown, inactive, no_device = decoy_cases(owner_session)
    answers = []
    for index, code in enumerate((real, unknown, inactive, no_device)):
        conv = add_conversation(owner_session, f"c-{index}", source_key=f"src-{index}")
        result = start(session, frozen_clock, seeded_rng, conv.id, code)
        answers.append((result.data, result.decision.model_dump(), result.ok))

    assert all(answer == answers[0] for answer in answers)
    rows = challenges(session)
    assert [row.employee_id is None for row in rows] == [False, True, True, True]
    assert all(row.status == "pending" for row in rows)


def test_a_decoy_sends_nothing_but_spends_the_source_quota(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    first, second = (
        add_conversation(owner_session, "a", source_key="shared"),
        add_conversation(owner_session, "b", source_key="shared"),
    )

    start(session, frozen_clock, seeded_rng, first.id, "NV9999")

    assert phone_messages(session, device.id, "otp") == []
    (entry,) = session.scalars(select(AuditLog)).all()
    assert entry.details["delivery"] == "decoy"
    assert entry.details["decoy_reason"] == "unknown_or_inactive_code"
    assert entry.target_id is None
    for index in range(2):
        extra = add_conversation(owner_session, f"x{index}", source_key="shared")
        start(session, frozen_clock, seeded_rng, extra.id, "NV9999")
    fourth = start(session, frozen_clock, seeded_rng, second.id, "NV0001")
    assert (fourth.decision.outcome, fourth.decision.reason) == ("denied", "source_otp_limit")


def test_source_limit_denial_is_the_same_for_a_real_and_an_unknown_code(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    for index in range(3):
        add_challenge(owner_session, source_key="busy", conversation_id=_conv(owner_session, index))
    real = add_conversation(owner_session, "r", source_key="busy")
    unknown = add_conversation(owner_session, "u", source_key="busy")

    a = start(session, frozen_clock, seeded_rng, real.id, "NV0001")
    b = start(session, frozen_clock, seeded_rng, unknown.id, "NV9999")

    assert (a.data, a.decision) == (b.data, b.decision)
    assert a.decision.reason == "source_otp_limit"


def _conv(owner_session, index: int) -> int:
    return add_conversation(owner_session, f"old-{index}", source_key=f"old-{index}").id


def employee_at_limit(owner_session, world):
    for index in range(3):
        add_challenge(
            owner_session,
            employee_id=world.alice.id,
            conversation_id=_conv(owner_session, index),
            source_key=f"elsewhere-{index}",
        )


def test_employee_limit_is_hidden_from_an_anonymous_caller(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    employee_at_limit(owner_session, world)
    conv = add_conversation(owner_session)
    other = add_conversation(owner_session, "o", source_key="o")

    limited = start(session, frozen_clock, seeded_rng, conv.id, "NV0001")
    unknown = start(session, frozen_clock, seeded_rng, other.id, "NV9999")

    assert (limited.data, limited.decision, limited.ok) == (unknown.data, unknown.decision, True)
    assert phone_messages(session, device.id, "otp") == []
    entry = session.scalars(
        select(AuditLog)
        .where(AuditLog.action == "identity.start_verification")
        .order_by(AuditLog.id)
    ).first()
    assert entry is not None
    assert entry.details["decoy_reason"] == "employee_otp_limit"
    spent = session.scalar(
        select(func.count())
        .select_from(OtpChallenge)
        .where(OtpChallenge.source_key == conv.source_key)
    )
    assert spent == 1


def test_employee_limit_is_shown_to_the_logged_in_owner(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    employee_at_limit(owner_session, world)
    conv = add_conversation(owner_session, authenticated=world.alice)

    result = start(session, frozen_clock, seeded_rng, conv.id, None)

    assert (result.decision.outcome, result.decision.reason) == ("denied", "employee_otp_limit")
