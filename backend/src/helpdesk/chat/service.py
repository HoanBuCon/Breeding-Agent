"""What Core does around every chat turn (AGENT_AND_POLICY section 6): the conversation lock for
the whole turn, the secret filter before the text leaves Core, Core's copy of the message, the
OTP check, the handoff button and the turn token Agent 67 must show on its way back.

Calls of one conversation are serialised by ``core.db.conversation_lock``, so the public methods
may be called from several threads.
"""

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from helpdesk.contract.agent_client import AgentClient, EventCallback, Turn, TurnReply
from helpdesk.contract.core_client import CoreClient
from helpdesk.contract.errors import ServiceUnavailableError
from helpdesk.contract.handoff import REASON_USER_REQUESTED
from helpdesk.contract.tools import OTP_INPUT
from helpdesk.core.db import LockTimeoutError, conversation_lock, database_text
from helpdesk.core.errors import DomainError
from helpdesk.core.logging import conversation_id_var
from helpdesk.core.run_context import RunContext
from helpdesk.gateway.escalation import escalate_conversation
from helpdesk.gateway.turns import OpenTurns
from helpdesk.models.conversations import Conversation
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.context import build_action_context, document_scope
from helpdesk.services.conversation import trace
from helpdesk.services.identity import verification
from helpdesk.services.identity.secret_filter import redact_secrets

logger = logging.getLogger(__name__)

EMPTY_MESSAGE_REPLY = "Bạn chưa nhập nội dung. Bạn cần mình giúp gì?"
NO_PENDING_VERIFICATION_REPLY = "Hiện không có yêu cầu xác minh nào đang chờ mã."
WRONG_CODE_REPLY = "Mã chưa đúng. Bạn còn {attempts_left} lần thử."
REQUESTED_WITH_TICKET = (
    "Mình đã chuyển yêu cầu của bạn cho kỹ thuật viên IT. "
    "Số ticket của bạn là {ticket_number}. Kỹ thuật viên sẽ liên hệ lại với bạn."
)
REQUESTED_WITHOUT_TICKET = (
    "Mình chưa tạo được ticket. Bạn vui lòng liên hệ trực tiếp bộ phận IT để được hỗ trợ."
)

_PORTAL = "portal"


@dataclass(frozen=True, slots=True)
class TurnResult:
    """``reply`` is None while the turn waits for the OTP. ``ui_action`` asks the client for the
    code box; it comes with a reply when the code sent earlier can still be used. ``events``
    are the progress events of the turn, in order."""

    reply: str | None
    ui_action: str | None = None
    events: tuple[dict[str, Any], ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class HumanHandoff:
    """What the "talk to a technician" button answers. ``ticket_number`` is None when the ticket
    service declined, in which case the text tells the person to call IT."""

    text: str
    ticket_number: str | None


class _Events:
    def __init__(self, callback: EventCallback | None) -> None:
        self.collected: list[dict[str, Any]] = []
        self._callback = callback

    def add(self, event: dict[str, Any]) -> None:
        self.collected.append(event)
        if self._callback is not None:
            self._callback(event)


class ChatService:
    def __init__(
        self,
        run_context: RunContext,
        agent: AgentClient,
        policy: PolicyEngine,
        turns: OpenTurns,
        on_event: EventCallback | None = None,
        core_client: CoreClient | None = None,
    ) -> None:
        self.agent = agent
        # What an assistant in another process calls back; the API serves it over HTTP.
        self.core_client = core_client
        self._rc = run_context
        self._policy = policy
        self._turns = turns
        self._on_event = on_event
        # None waits for the lock for ever (terminal chat). The API sets a few seconds so that
        # parallel requests on one conversation answer ``conversation_busy`` instead of piling up.
        self.lock_timeout: float | None = None

    def send_message(
        self,
        conversation_id: int,
        text: str,
        on_event: EventCallback | None = None,
        admit: Callable[[], None] | None = None,
    ) -> TurnResult:
        """One user message. When the thread waits for an OTP, the message ends that wait
        and is answered in the same turn; the code stays usable until it expires.

        ``admit`` runs once the conversation lock is held, before anything is stored; it raises
        to refuse the turn. It is where a limit that counts turns can be checked without a race."""
        if not text.strip():
            return TurnResult(EMPTY_MESSAGE_REPLY)
        events = _Events(on_event or self._on_event)
        with self._lock(conversation_id):
            if admit is not None:
                admit()
            thread_id = self._thread_id(conversation_id)
            try:
                self.agent.awaits_code(thread_id)
            except (ServiceUnavailableError, LockTimeoutError):
                # Kept for the technician the person may turn to, once: trying again must not
                # use up the turns of the conversation.
                self._store_user_message(conversation_id, text, unless_repeated=True)
                raise
            message_id, shown = self._store_user_message(conversation_id, text)
            code_is_live = self._code_is_live(conversation_id)
            with self._turn(conversation_id, thread_id, message_id) as turn:
                reply = self.agent.send_message(
                    turn, shown, code_is_live=code_is_live, on_event=events.add
                )
            return self._result(conversation_id, reply, events)

    def submit_otp(
        self, conversation_id: int, code: str, on_event: EventCallback | None = None
    ) -> TurnResult:
        """The code from the OTP box. It is checked here, outside the graph and the model; only
        a final outcome reaches the agent, a wrong code leaves the box open.

        The outcome resumes the thread, or starts a turn when the user wrote messages in the
        meantime. Every final outcome closes the challenge, so a code starts one turn at most."""
        events = _Events(on_event or self._on_event)
        with self._lock(conversation_id):
            thread_id = self._thread_id(conversation_id)
            # Asked first: an assistant that is down must not use up the code.
            waiting = self.agent.awaits_code(thread_id)
            if not waiting and self._pending_code_expiry(conversation_id) is None:
                return TurnResult(NO_PENDING_VERIFICATION_REPLY)
            outcome = self._verify(conversation_id, code)
            if outcome.status == "wrong_code":
                reply = WRONG_CODE_REPLY.format(attempts_left=outcome.attempts_left)
                return TurnResult(reply, OTP_INPUT)
            with self._turn(conversation_id, thread_id, None) as turn:
                answer = self.agent.code_checked(turn, outcome.status, on_event=events.add)
            return self._result(conversation_id, answer, events)

    def pending_ui_action(self, conversation_id: int) -> str | None:
        """``otp_input`` while a code can be entered, so a reloaded page can show the box. An
        assistant that does not answer, or is busy with a turn, counts as not waiting."""
        try:
            if self.agent.awaits_code(self._thread_id(conversation_id)):
                return OTP_INPUT
        except (ServiceUnavailableError, LockTimeoutError):
            logger.warning("assistant not reachable: only Core's code state is shown")
        return self._code_box(conversation_id)

    def request_human(self, conversation_id: int) -> HumanHandoff:
        """The "talk to a technician" button (FR-CHAT-03): flag or open the handoff ticket as the
        person, then have the answer recorded in the history. A second press changes nothing."""
        with self._lock(conversation_id):
            thread_id = self._thread_id(conversation_id)
            ticket = escalate_conversation(
                self._rc,
                self._policy,
                conversation_id,
                reason=REASON_USER_REQUESTED,
                channel=_PORTAL,
            )
            number = ticket.get("ticket_number") if ticket is not None else None
            text = (
                REQUESTED_WITHOUT_TICKET
                if number is None
                else REQUESTED_WITH_TICKET.format(ticket_number=number)
            )
            try:
                with self._turn(conversation_id, thread_id, None) as turn:
                    self.agent.note_handoff(turn, text)
            except (ServiceUnavailableError, LockTimeoutError):
                # The ticket exists; the person must get its number whatever the assistant does.
                logger.warning("handoff not recorded in the history: assistant not reachable")
            return HumanHandoff(text, number)

    @contextmanager
    def _lock(self, conversation_id: int) -> Iterator[None]:
        """One turn at a time per conversation; log lines written meanwhile carry its id."""
        token = conversation_id_var.set(str(conversation_id))
        try:
            with conversation_lock(self._rc.engine, conversation_id, timeout=self.lock_timeout):
                yield
        finally:
            conversation_id_var.reset(token)

    @contextmanager
    def _turn(self, conversation_id: int, thread_id: str, message_id: int | None) -> Iterator[Turn]:
        with self._rc.session_factory() as session:
            ctx = build_action_context(
                session,
                conversation_id,
                channel="agent",
                policy_mode=self._rc.settings.policy_mode,
                request_id=f"{conversation_id}:turn",
                require_active=False,
            )
        scope = document_scope(ctx)
        with self._turns.open(conversation_id, message_id, scope) as token:
            yield Turn(token, conversation_id, thread_id, scope)

    def _result(self, conversation_id: int, reply: TurnReply, events: _Events) -> TurnResult:
        ui_action = OTP_INPUT if reply.awaiting_code else self._code_box(conversation_id)
        return TurnResult(reply.text, ui_action, tuple(events.collected))

    def _thread_id(self, conversation_id: int) -> str:
        with self._rc.session_factory() as session:
            conversation = session.get(Conversation, conversation_id)
            if conversation is None:
                raise DomainError("conversation_not_found", "Không tìm thấy hội thoại.")
            return conversation.public_id

    def _store_user_message(
        self, conversation_id: int, text: str, *, unless_repeated: bool = False
    ) -> tuple[int, str]:
        """Core's copy of the message; returns its id and the text with secrets removed."""
        with self._rc.session_factory() as session:
            shown = redact_secrets(
                session,
                conversation_id,
                text,
                clock=self._rc.clock,
                secret=self._rc.settings.app_secret_key.get_secret_value(),
            ).text
            content = database_text(shown)
            message = trace.latest_requester_message(session, conversation_id)
            if message is None or message.content != content or not unless_repeated:
                message = trace.add_requester_message(
                    session, self._rc.clock, conversation_id, content
                )
            session.commit()
            return message.id, shown

    def _pending_code_expiry(self, conversation_id: int) -> datetime | None:
        with self._rc.session_factory() as session:
            return verification.pending_code_expiry(session, conversation_id)

    def _code_is_live(self, conversation_id: int) -> bool:
        expires_at = self._pending_code_expiry(conversation_id)
        return expires_at is not None and self._rc.clock.now() < expires_at

    def _code_box(self, conversation_id: int) -> str | None:
        return OTP_INPUT if self._code_is_live(conversation_id) else None

    def _verify(self, conversation_id: int, code: str) -> verification.VerifyResult:
        rc = self._rc
        with rc.session_factory() as session:
            ctx = build_action_context(
                session,
                conversation_id,
                channel=_PORTAL,
                policy_mode=rc.settings.policy_mode,
                request_id=f"{conversation_id}:otp",
            )
            outcome = verification.verify_otp(
                session,
                ctx,
                code,
                clock=rc.clock,
                secret=rc.settings.app_secret_key.get_secret_value(),
            )
            session.commit()
        return outcome
