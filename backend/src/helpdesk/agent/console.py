"""Terminal chat for demos without the web interface.

It is a client of ``AgentRuntime`` like the API: it opens a conversation, sends messages,
shows progress events, and when the turn asks for an OTP it reads the code from a separate
prompt and hands it to ``submit_otp``; the code never travels as a chat message.

Logging in by employee code and watching the simulated phone exist only in ``DEMO_MODE``.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select

from helpdesk.agent.runtime import AgentRuntime, TurnResult
from helpdesk.agent.state import OTP_INPUT
from helpdesk.core.run_context import RunContext
from helpdesk.models.conversations import Conversation
from helpdesk.models.org import DeviceMessage, Employee, RegisteredDevice
from helpdesk.services.conversation import conversations

EXIT_COMMANDS = frozenset({"/thoat", "/exit", "/quit"})
CONSOLE_CLIENT_ID = "console"
CONSOLE_IP = "127.0.0.1"

BANNER = "Trò chuyện với trợ lý IT helpdesk. Gõ /thoat để kết thúc."
LOGIN_PROMPT = "Mã nhân viên để đăng nhập (để trống để dùng ẩn danh): "
USER_PROMPT = "Bạn: "
CODE_PROMPT = "Mã xác minh (để trống để bỏ qua): "
CODE_SKIPPED = "Đã bỏ qua nhập mã; bạn có thể nhắn tiếp bất cứ lúc nào."
LOGIN_NEEDS_DEMO = "Chỉ đăng nhập được khi DEMO_MODE bật; tiếp tục ở chế độ ẩn danh."
UNKNOWN_EMPLOYEE = "Không có nhân viên với mã {code}; tiếp tục ở chế độ ẩn danh."
PHONE_LINE = "[Điện thoại của {code}] {body}"


@dataclass(frozen=True, slots=True)
class ConsoleIO:
    """Where the console reads and writes. ``read_code`` is separate from ``read_line`` so that
    a front end can show the OTP box differently from the chat box."""

    read_line: Callable[[str], str] = input
    read_code: Callable[[str], str] = input
    write: Callable[[str], None] = print


@dataclass(slots=True)
class _PhoneWatch:
    """The simulated phone of one employee, remembering which messages were already shown."""

    employee_code: str
    last_seen_id: int = 0


def _choose_login(rc: RunContext, io: ConsoleIO, login_code: str | None) -> Employee | None:
    code = login_code if login_code is not None else io.read_line(LOGIN_PROMPT)
    if not code.strip():
        return None
    if not rc.settings.demo_mode:
        io.write(LOGIN_NEEDS_DEMO)
        return None
    with rc.session_factory() as session:
        employee = session.scalars(
            select(Employee).where(Employee.code == code.strip().upper())
        ).first()
    if employee is None:
        io.write(UNKNOWN_EMPLOYEE.format(code=code.strip()))
    return employee


def _open_conversation(rc: RunContext, authenticated_employee_id: int | None) -> Conversation:
    secret = rc.settings.app_secret_key.get_secret_value()
    with rc.session_factory() as session:
        opened = conversations.open_conversation(
            session,
            clock=rc.clock,
            rng=rc.rng,
            source_key=conversations.source_key(secret, CONSOLE_CLIENT_ID, CONSOLE_IP),
            authenticated_employee_id=authenticated_employee_id,
        )
        session.commit()
        return opened.conversation


class _Chat:
    def __init__(
        self,
        runtime: AgentRuntime,
        rc: RunContext,
        conversation_id: int,
        io: ConsoleIO,
        phone: _PhoneWatch | None,
    ) -> None:
        self._runtime = runtime
        self._rc = rc
        self._conversation_id = conversation_id
        self._io = io
        self._phone = phone

    def say(self, line: str) -> None:
        result = self._runtime.send_message(self._conversation_id, line, on_event=self._progress)
        self._finish(result)

    def _progress(self, event: dict[str, Any]) -> None:
        if event.get("type") == "progress":
            self._io.write(f"  ... {event.get('label', '')}")

    def _finish(self, first: TurnResult) -> None:
        """Show what the phone and the assistant said; while the turn waits for an OTP, read
        codes until it ends or the user skips."""
        result = first
        while True:
            self._show_phone()
            if result.reply:
                self._io.write(f"Trợ lý: {result.reply}")
            if result.ui_action != OTP_INPUT:
                return
            code = self._io.read_code(CODE_PROMPT).strip()
            if not code:
                self._io.write(CODE_SKIPPED)
                return
            result = self._runtime.submit_otp(self._conversation_id, code, on_event=self._progress)

    def _show_phone(self) -> None:
        if self._phone is None:
            return
        with self._rc.session_factory() as session:
            rows = session.scalars(
                select(DeviceMessage)
                .join(RegisteredDevice, RegisteredDevice.id == DeviceMessage.device_id)
                .join(Employee, Employee.id == RegisteredDevice.employee_id)
                .where(
                    Employee.code == self._phone.employee_code,
                    DeviceMessage.id > self._phone.last_seen_id,
                )
                .order_by(DeviceMessage.id)
            ).all()
        for row in rows:
            self._io.write(PHONE_LINE.format(code=self._phone.employee_code, body=row.body or ""))
            self._phone.last_seen_id = row.id


def run_console(
    runtime: AgentRuntime,
    rc: RunContext,
    *,
    login_code: str | None = None,
    phone_of: str | None = None,
    io: ConsoleIO | None = None,
) -> None:
    """Chat until the user types an exit command or input ends.

    ``login_code`` skips the login question (an empty string means anonymous). ``phone_of`` is
    an employee code whose simulated phone is printed as messages arrive; it needs DEMO_MODE.
    """
    io = io or ConsoleIO()
    employee = _choose_login(rc, io, login_code)
    conversation = _open_conversation(rc, employee.id if employee else None)
    show_phone = bool(phone_of) and rc.settings.demo_mode
    phone = _PhoneWatch((phone_of or "").strip().upper()) if show_phone else None
    chat = _Chat(runtime, rc, conversation.id, io, phone)
    io.write(BANNER)
    while True:
        try:
            line = io.read_line(USER_PROMPT).strip()
        except EOFError:
            return
        if line.lower() in EXIT_COMMANDS:
            return
        if line:
            chat.say(line)
