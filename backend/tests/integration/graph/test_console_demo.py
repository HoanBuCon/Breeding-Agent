"""The terminal chat: login rules, the separate OTP prompt, the simulated phone."""

import uuid
from dataclasses import replace

import pytest
from company_rows import build_world
from graph_support import make_runtime
from identity_rows import add_device, phone_otp
from sqlalchemy import select

from helpdesk.agent.console import (
    BANNER,
    CODE_PROMPT,
    CODE_SKIPPED,
    LOGIN_NEEDS_DEMO,
    ConsoleIO,
    run_console,
)
from helpdesk.agent.llm.fake import text_reply, tool_call_reply
from helpdesk.agent.toolset import build_registry
from helpdesk.models.conversations import Conversation


class Script:
    """Scripted terminal: lines typed by the user, and a recorder for what is printed."""

    def __init__(self, lines: list[str], read_code=None) -> None:
        self._lines = iter(lines)
        self.output: list[str] = []
        self.code_prompts = 0
        self._read_code = read_code
        self.io = ConsoleIO(self._read_line, self._code, self.output.append)

    def _read_line(self, prompt: str) -> str:
        try:
            return next(self._lines)
        except StopIteration:
            raise EOFError from None

    def _code(self, prompt: str) -> str:
        assert prompt == CODE_PROMPT
        self.code_prompts += 1
        assert self._read_code is not None
        return self._read_code()


def all_tools():
    registry = build_registry()
    return [spec for name in registry.names() if (spec := registry.get(name)) is not None]


@pytest.fixture
def demo_rc(rc):
    return replace(rc, settings=rc.settings.model_copy(update={"demo_mode": True}))


def test_anonymous_chat_with_the_otp_box_and_the_phone(demo_rc, owner_session):
    world = build_world(owner_session, locked=True)
    device = add_device(owner_session, world.alice)
    runtime, _ = make_runtime(
        demo_rc,
        [
            tool_call_reply(("start_identity_verification", {"employee_code": "NV0001"})),
            tool_call_reply(("unlock_account", {}), id_prefix="u"),
            text_reply("Đã mở khóa cho bạn."),
        ],
        all_tools(),
    )
    script = Script(
        ["", "Tôi là NV0001, tài khoản bị khóa", "/thoat"],
        read_code=lambda: phone_otp(owner_session, device.id),
    )

    run_console(runtime, demo_rc, phone_of="nv0001", io=script.io)

    assert script.output[0] == BANNER
    phone_line = next(i for i, line in enumerate(script.output) if line.startswith("[Điện thoại"))
    assert "Mã xác minh của bạn" in script.output[phone_line]
    assert script.output[-1] == "Trợ lý: Đã mở khóa cho bạn."
    assert script.code_prompts == 1
    assert any(line.startswith("  ... ") for line in script.output)


def test_a_demo_login_opens_an_authenticated_conversation(demo_rc, owner_session):
    world = build_world(owner_session, locked=False)
    runtime, _ = make_runtime(demo_rc, [text_reply("Chào Alice.")], [])
    script = Script(["Xin chào", "/thoat"])

    run_console(runtime, demo_rc, login_code="NV0001", io=script.io)

    owner_session.expire_all()
    conversation = owner_session.scalars(select(Conversation)).one()
    assert conversation.authenticated_employee_id == world.alice.id
    assert "Trợ lý: Chào Alice." in script.output


def test_login_is_refused_outside_demo_mode(rc, owner_session):
    build_world(owner_session, locked=False)
    runtime, _ = make_runtime(rc, [], [])
    script = Script(["/thoat"])

    run_console(runtime, rc, login_code="NV0001", io=script.io)

    owner_session.expire_all()
    assert owner_session.scalars(select(Conversation)).one().authenticated_employee_id is None
    assert LOGIN_NEEDS_DEMO in script.output


def test_the_phone_stays_hidden_outside_demo_mode(rc, owner_session):
    world = build_world(owner_session, locked=True)
    add_device(owner_session, world.alice)
    runtime, _ = make_runtime(
        rc,
        [tool_call_reply(("start_identity_verification", {"employee_code": "NV0001"}))],
        all_tools(),
    )
    script = Script(["", "Tôi là NV0001", "/thoat"], read_code=lambda: "")

    run_console(runtime, rc, phone_of="NV0001", io=script.io)

    assert not any("Điện thoại" in line for line in script.output)


def test_skipping_the_code_prompt_returns_to_the_chat(rc, owner_session):
    world = build_world(owner_session, locked=True)
    add_device(owner_session, world.alice)
    runtime, _ = make_runtime(
        rc,
        [
            tool_call_reply(("start_identity_verification", {"employee_code": "NV0001"})),
            text_reply("Chưa xác minh nên mình chưa mở khóa được."),
        ],
        all_tools(),
    )
    script = Script(["", "Tôi là NV0001", "thôi không nhập", "/thoat"], read_code=lambda: "")

    run_console(runtime, rc, io=script.io)

    # The code is still valid, so the prompt comes back after the answer.
    assert script.output[-2:] == [
        "Trợ lý: Chưa xác minh nên mình chưa mở khóa được.",
        CODE_SKIPPED,
    ]


def test_an_unknown_login_code_falls_back_to_anonymous(demo_rc, owner_session):
    build_world(owner_session, locked=False)
    runtime, _ = make_runtime(demo_rc, [], [])
    script = Script(["/thoat"])

    run_console(runtime, demo_rc, login_code=f"NV{uuid.uuid4().int % 9000 + 1000}", io=script.io)

    assert any("tiếp tục ở chế độ ẩn danh" in line for line in script.output)
