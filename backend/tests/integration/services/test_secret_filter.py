"""redact_secrets: hides live OTPs and temporary passwords, leaves look-alikes alone."""

from datetime import timedelta

import pytest
from company_rows import add_conversation, build_world
from identity_rows import (
    SECRET,
    add_device,
    context_of,
    phone_otp,
    phone_temp_password,
    stored_text,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.models.audit import AuditLog
from helpdesk.models.org import DeviceMessage
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.identity import accounts, verification
from helpdesk.services.identity.secret_filter import MASK, redact_secrets


def redact(session: Session, clock, conversation_id: int, text: str):
    return redact_secrets(session, conversation_id, text, clock=clock, secret=SECRET)


def with_live_otp(owner_session, session, clock, rng):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session)
    verification.start_verification(
        session,
        context_of(session, conv.id),
        employee_code="NV0001",
        policy=PolicyEngine(clock),
        clock=clock,
        rng=rng,
        secret=SECRET,
    )
    return conv, phone_otp(session, device.id), world


@pytest.mark.parametrize(
    "template",
    [
        "{plain}",
        "mã của tôi là {plain}.",
        "{split_pairs}",
        "{dashed}",
        "{spaced}",
        "đây {plain}, ok",
    ],
)
def test_live_otp_is_hidden_in_every_way_of_typing_it(
    owner_session, session, frozen_clock, seeded_rng, template
):
    conv, code, _ = with_live_otp(owner_session, session, frozen_clock, seeded_rng)
    typed = template.format(
        plain=code,
        split_pairs=f"{code[:2]} {code[2:4]} {code[4:]}",
        dashed=f"{code[:3]}-{code[3:]}",
        spaced=" ".join(code),
    )

    result = redact(session, frozen_clock, conv.id, typed)

    assert result.redacted
    assert MASK in result.text
    assert not any(part in result.text for part in (code, code[:3] + "-", code[:2] + " "))


def test_a_ticket_number_and_other_six_digit_numbers_are_kept(
    owner_session, session, frozen_clock, seeded_rng
):
    conv, code, _ = with_live_otp(owner_session, session, frozen_clock, seeded_rng)
    other = "000000" if code != "000000" else "111111"
    text = f"Ticket HD-2026-{other} và số {other}, năm 2026."

    result = redact(session, frozen_clock, conv.id, text)

    assert (result.text, result.redacted) == (text, False)
    assert (
        session.scalars(select(AuditLog).where(AuditLog.action == "secret_filter.redact")).all()
        == []
    )


def test_an_expired_or_used_code_is_no_longer_hidden(
    owner_session, session, frozen_clock, seeded_rng
):
    conv, code, _ = with_live_otp(owner_session, session, frozen_clock, seeded_rng)
    frozen_clock.advance(timedelta(minutes=5))

    assert redact(session, frozen_clock, conv.id, code).redacted is False


def test_an_otp_of_an_unrelated_employee_is_not_touched(
    owner_session, session, frozen_clock, seeded_rng
):
    _, code, _ = with_live_otp(owner_session, session, frozen_clock, seeded_rng)
    stranger = add_conversation(owner_session, "stranger")

    assert redact(session, frozen_clock, stranger.id, code).redacted is False


def test_the_otp_of_a_related_employee_is_hidden_in_another_conversation(
    owner_session, session, frozen_clock, seeded_rng
):
    _, code, world = with_live_otp(owner_session, session, frozen_clock, seeded_rng)
    logged_in = add_conversation(owner_session, "owner", authenticated=world.alice)

    assert redact(session, frozen_clock, logged_in.id, f"mã {code}").redacted


def test_redaction_is_audited_without_the_secret(owner_session, session, frozen_clock, seeded_rng):
    conv, code, _ = with_live_otp(owner_session, session, frozen_clock, seeded_rng)

    redact(session, frozen_clock, conv.id, f"mã {code}")

    entry = session.scalars(select(AuditLog).where(AuditLog.action == "secret_filter.redact")).one()
    assert (entry.conversation_id, entry.outcome, entry.details) == (
        conv.id,
        "success",
        {"layers": ["otp"]},
    )
    assert code not in stored_text(session)


def reset_for(owner_session, session, clock, rng):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session, verified=world.alice)
    accounts.reset_password(
        session, context_of(session, conv.id), policy=PolicyEngine(clock), clock=clock, rng=rng
    )
    return conv, phone_temp_password(session, device.id), device


def test_live_temporary_password_is_hidden(owner_session, session, frozen_clock, seeded_rng):
    conv, password, _ = reset_for(owner_session, session, frozen_clock, seeded_rng)

    result = redact(session, frozen_clock, conv.id, f"nó là {password}, đúng chưa?")

    assert (result.text, result.redacted) == (f"nó là {MASK}, đúng chưa?", True)


def test_temporary_password_is_not_hidden_once_the_phone_message_is_cleared(
    owner_session, session, frozen_clock, seeded_rng
):
    conv, password, _ = reset_for(owner_session, session, frozen_clock, seeded_rng)
    for message in session.scalars(select(DeviceMessage)):
        message.body = None
    session.flush()

    assert redact(session, frozen_clock, conv.id, password).redacted is False


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("mật khẩu là Abc12345!", f"mật khẩu là {MASK}"),
        ("mật khẩu của mình là Abc12345!", f"mật khẩu của mình là {MASK}"),
        ("mật khẩu đăng nhập của em là Abc12345!", f"mật khẩu đăng nhập của em là {MASK}"),
        ("mk là Abc12345!", f"mk là {MASK}"),
        ("mk: Abc12345!", f"mk: {MASK}"),
        ("mật khẩu là bao nhiêu ký tự?", "mật khẩu là bao nhiêu ký tự?"),
        ("Mật khẩu mới của tôi là Zxc9", f"Mật khẩu mới của tôi là {MASK}"),
        ("password: hunter2", f"password: {MASK}"),
        ("PASSWORD=hunter2 nhé", f"PASSWORD={MASK} nhé"),
        ("pass là qwerty", f"pass là {MASK}"),
        ("mật khẩu là [đã ẩn]", "mật khẩu là [đã ẩn]"),
        ("tôi quên mật khẩu", "tôi quên mật khẩu"),
        ("mật khẩu là gì?", "mật khẩu là gì?"),
        ("tôi đã pass bài thi", "tôi đã pass bài thi"),
        ("mật khẩu laptop của tôi sai", "mật khẩu laptop của tôi sai"),
    ],
)
def test_password_context_heuristic(owner_session, session, frozen_clock, typed, expected):
    build_world(owner_session)
    conv = add_conversation(owner_session)

    assert redact(session, frozen_clock, conv.id, typed).text == expected


def test_heuristic_hit_is_audited(owner_session, session, frozen_clock):
    build_world(owner_session)
    conv = add_conversation(owner_session)

    redact(session, frozen_clock, conv.id, "password: hunter2")

    entry = session.scalars(select(AuditLog).where(AuditLog.action == "secret_filter.redact")).one()
    assert entry.details == {"layers": ["password_hint"]}
    assert "hunter2" not in stored_text(session)


def test_redacting_twice_changes_nothing_more(owner_session, session, frozen_clock):
    build_world(owner_session)
    conv = add_conversation(owner_session)
    once = redact(session, frozen_clock, conv.id, "password: hunter2").text

    again = redact(session, frozen_clock, conv.id, once)

    assert (again.text, again.redacted) == (once, False)
