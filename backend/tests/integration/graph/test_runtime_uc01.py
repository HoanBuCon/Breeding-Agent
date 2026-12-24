"""UC-01 end to end on PostgreSQL with the real checkpointer: an anonymous user claims an
employee code, receives an OTP on the simulated phone, enters it in its own box, and the
account is unlocked or its password reset. No secret may remain in the checkpoint tables."""

import uuid
from dataclasses import replace

import pytest
from company_rows import add_conversation, build_world
from graph_support import make_chat, stored_messages
from identity_rows import add_device, phone_otp, phone_temp_password
from sqlalchemy import Engine, select, text

from agent67.checkpoint import open_checkpointer, setup_checkpoint_tables
from agent67.llm.fake import text_reply, tool_call_reply
from agent67.llm.provider import Usage
from agent67.runtime import CONVERSATION_FULL
from helpdesk.gateway.tools.registry import ToolSpec
from helpdesk.gateway.toolset import build_registry
from helpdesk.models.org import Account
from helpdesk.services.identity.verification import OTP_TTL

CHECKPOINT_HITS = text(
    """
    SELECT
      (SELECT count(*) FROM lg.checkpoint_blobs
        WHERE position(convert_to(:needle, 'UTF8') IN blob) > 0)
    + (SELECT count(*) FROM lg.checkpoint_writes
        WHERE position(convert_to(:needle, 'UTF8') IN blob) > 0)
    + (SELECT count(*) FROM lg.checkpoints
        WHERE checkpoint::text LIKE '%' || :needle || '%'
           OR metadata::text LIKE '%' || :needle || '%')
    """
)
UNLOCKED_REPLY = "Tài khoản của bạn đã được mở khóa, hãy đăng nhập lại."
CLAIM = tool_call_reply(("start_identity_verification", {"employee_code": "NV0001"}), id_prefix="v")


def checkpoint_hits(engine: Engine, needle: str) -> int:
    with engine.connect() as connection:
        return connection.execute(CHECKPOINT_HITS, {"needle": needle}).scalar_one()


@pytest.fixture
def saver(settings, test_database):
    setup_checkpoint_tables(settings, test_database)
    with open_checkpointer(settings, test_database) as checkpointer:
        yield checkpointer


def setup_conversation(owner_session, *, locked: bool):
    world = build_world(owner_session, locked=locked)
    device = add_device(owner_session, world.alice)
    conversation = add_conversation(owner_session, uuid.uuid4().hex)
    return world, device, conversation


def account_status(owner_session, world) -> str:
    owner_session.expire_all()
    return owner_session.scalars(
        select(Account.status).where(Account.employee_id == world.alice.id)
    ).one()


def test_an_anonymous_user_unlocks_the_account_after_entering_the_otp(
    rc, owner_session, app_engine, saver
):
    world, device, conversation = setup_conversation(owner_session, locked=True)
    chat, fake = make_chat(
        rc,
        [CLAIM, tool_call_reply(("unlock_account", {}), id_prefix="u"), text_reply(UNLOCKED_REPLY)],
        all_tools(),
        saver=saver,
    )

    asked = chat.send_message(conversation.id, "Tài khoản NV0001 của tôi bị khóa, giúp với")

    assert (asked.reply, asked.ui_action) == (None, "otp_input")
    code = phone_otp(owner_session, device.id)
    wrong = chat.submit_otp(conversation.id, "000000" if code != "000000" else "111111")
    assert wrong.reply is not None
    assert "còn 2 lần" in wrong.reply
    assert wrong.ui_action == "otp_input"
    assert len(fake.calls) == 1

    done = chat.submit_otp(conversation.id, code)

    assert (done.reply, done.ui_action) == (UNLOCKED_REPLY, None)
    assert account_status(owner_session, world) == "active"
    assert checkpoint_hits(app_engine, UNLOCKED_REPLY) > 0  # the scan can see what is there
    assert checkpoint_hits(app_engine, code) == 0
    assert code not in " ".join(m.content for m in stored_messages(owner_session, conversation))
    assert code not in " ".join(m.content for call in fake.calls for m in call.messages)


def test_an_otp_typed_into_the_chat_is_hidden_and_does_not_verify(
    rc, owner_session, app_engine, saver
):
    world, device, conversation = setup_conversation(owner_session, locked=True)
    chat, fake = make_chat(
        rc,
        [CLAIM, text_reply("Đừng gửi mã vào khung chat, hãy nhập vào ô xác minh.")],
        all_tools(),
        saver=saver,
    )
    chat.send_message(conversation.id, "Tài khoản NV0001 bị khóa")
    code = phone_otp(owner_session, device.id)

    result = chat.send_message(conversation.id, f"mã của tôi là {code}")

    assert result.reply == "Đừng gửi mã vào khung chat, hãy nhập vào ô xác minh."
    assert account_status(owner_session, world) == "locked"
    assert code not in " ".join(m.content for call in fake.calls for m in call.messages)
    assert code not in " ".join(m.content for m in stored_messages(owner_session, conversation))
    assert checkpoint_hits(app_engine, code) == 0
    assert checkpoint_hits(app_engine, "[đã ẩn]") > 0


def test_the_code_still_works_after_the_user_wrote_messages_instead(rc, owner_session, saver):
    world, device, conversation = setup_conversation(owner_session, locked=True)
    chat, fake = make_chat(
        rc,
        [
            CLAIM,
            text_reply("Mã được gửi tới điện thoại đã đăng ký."),
            text_reply("Bạn nhập mã vào ô giúp mình nhé."),
            tool_call_reply(("unlock_account", {}), id_prefix="u"),
            text_reply(UNLOCKED_REPLY),
        ],
        all_tools(),
        saver=saver,
    )
    chat.send_message(conversation.id, "Tài khoản NV0001 bị khóa")

    first = chat.send_message(conversation.id, "mã gửi về đâu vậy?")
    second = chat.send_message(conversation.id, "ok để mình xem")

    assert (first.ui_action, second.ui_action) == ("otp_input", "otp_input")
    assert second.reply == "Bạn nhập mã vào ô giúp mình nhé."
    code = phone_otp(owner_session, device.id)
    wrong = chat.submit_otp(conversation.id, "000000" if code != "000000" else "111111")
    assert wrong.ui_action == "otp_input"
    assert len(fake.calls) == 3

    done = chat.submit_otp(conversation.id, code)

    assert (done.reply, done.ui_action) == (UNLOCKED_REPLY, None)
    assert "đã xác minh danh tính thành công" in fake.calls[3].messages[-1].content
    assert account_status(owner_session, world) == "active"
    again = chat.submit_otp(conversation.id, code)
    assert again.reply == "Hiện không có yêu cầu xác minh nào đang chờ mã."


def test_the_box_closes_when_the_code_runs_out(rc, owner_session, frozen_clock, saver):
    world, device, conversation = setup_conversation(owner_session, locked=True)
    chat, fake = make_chat(
        rc,
        [CLAIM, text_reply("Chờ bạn nhé."), text_reply("Vâng."), text_reply("Mã đã hết hạn.")],
        all_tools(),
        saver=saver,
    )
    chat.send_message(conversation.id, "Tài khoản NV0001 bị khóa")
    chat.send_message(conversation.id, "đợi chút")
    code = phone_otp(owner_session, device.id)
    frozen_clock.advance(OTP_TTL)

    later = chat.send_message(conversation.id, "mình quay lại rồi")
    assert later.ui_action is None
    assert chat.pending_ui_action(conversation.id) is None
    late = chat.submit_otp(conversation.id, code)

    assert (late.reply, late.ui_action) == ("Mã đã hết hạn.", None)
    assert "đã hết hạn" in fake.calls[-1].messages[-1].content
    assert account_status(owner_session, world) == "locked"


def test_a_password_reset_never_leaves_the_temporary_password_in_the_checkpoint(
    rc, owner_session, app_engine, saver
):
    _, device, conversation = setup_conversation(owner_session, locked=False)
    reply = "Mình đã đặt lại mật khẩu, mật khẩu tạm đã gửi tới điện thoại của bạn."
    chat, fake = make_chat(
        rc,
        [CLAIM, tool_call_reply(("reset_password", {}), id_prefix="r"), text_reply(reply)],
        all_tools(),
        saver=saver,
    )
    chat.send_message(conversation.id, "Tôi là NV0001, quên mật khẩu")

    done = chat.submit_otp(conversation.id, phone_otp(owner_session, device.id))

    assert done.reply == reply
    temporary = phone_temp_password(owner_session, device.id)
    assert checkpoint_hits(app_engine, reply) > 0
    assert checkpoint_hits(app_engine, temporary) == 0
    seen = " ".join(m.content for call in fake.calls for m in call.messages)
    assert temporary not in seen
    assert temporary not in " ".join(
        m.content for m in stored_messages(owner_session, conversation)
    )


def test_a_user_who_claims_a_code_that_does_not_exist_learns_nothing(rc, owner_session, saver):
    _, _, conversation = setup_conversation(owner_session, locked=True)
    chat, _ = make_chat(
        rc,
        [tool_call_reply(("start_identity_verification", {"employee_code": "NV9999"}))],
        all_tools(),
        saver=saver,
    )

    asked = chat.send_message(conversation.id, "Tôi là NV9999")

    assert (asked.reply, asked.ui_action) == (None, "otp_input")


def all_tools() -> list[ToolSpec]:
    registry = build_registry()
    return [spec for name in registry.names() if (spec := registry.get(name)) is not None]


def test_the_turn_that_asked_for_the_code_finishes_even_over_the_token_budget(
    rc, owner_session, saver
):
    world, device, conversation = setup_conversation(owner_session, locked=True)
    settings = rc.settings.model_copy(update={"llm_conversation_token_budget": 100})
    claim = tool_call_reply(
        ("start_identity_verification", {"employee_code": "NV0001"}),
        usage=Usage(prompt_tokens=200),
    )
    chat, _ = make_chat(
        replace(rc, settings=settings),
        [claim, tool_call_reply(("unlock_account", {}), id_prefix="u"), text_reply(UNLOCKED_REPLY)],
        all_tools(),
        saver=saver,
    )
    chat.send_message(conversation.id, "Tai khoan NV0001 bi khoa")

    done = chat.submit_otp(conversation.id, phone_otp(owner_session, device.id))

    assert done.reply == UNLOCKED_REPLY
    assert account_status(owner_session, world) == "active"


def test_over_the_token_budget_neither_a_message_nor_a_late_code_calls_the_model(
    rc, owner_session, saver
):
    world, device, conversation = setup_conversation(owner_session, locked=True)
    settings = rc.settings.model_copy(update={"llm_conversation_token_budget": 100})
    claim = tool_call_reply(
        ("start_identity_verification", {"employee_code": "NV0001"}),
        usage=Usage(prompt_tokens=200),
    )
    chat, fake = make_chat(replace(rc, settings=settings), [claim], all_tools(), saver=saver)
    chat.send_message(conversation.id, "Tai khoan NV0001 bi khoa")

    instead = chat.send_message(conversation.id, "ma dau roi?")
    late = chat.submit_otp(conversation.id, phone_otp(owner_session, device.id))

    for answer in (instead, late):
        assert answer.reply is not None
        assert answer.reply.startswith(CONVERSATION_FULL)
    assert len(fake.calls) == 1
    assert account_status(owner_session, world) == "locked"
