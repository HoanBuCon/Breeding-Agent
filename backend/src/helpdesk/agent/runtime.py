"""The only entry point to the agent for the CLI and the future API (AGENT_AND_POLICY section 6).

Everything that must happen around the graph is here: the conversation lock for the whole turn,
the secret filter before the text reaches the graph or the database, the check for a pending OTP
prompt before choosing between new input and resume, OTP verification outside the graph, and
repair of the thread when a turn dies.

Calls of one conversation are serialised by ``core.db.conversation_lock``, so the two public
methods may be called from several threads.
"""

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.errors import GraphRecursionError
from langgraph.types import Command, RetryPolicy, StreamMode
from sqlalchemy import select

from helpdesk.agent.gateway import ToolGateway
from helpdesk.agent.graph import GraphApp, build_graph
from helpdesk.agent.llm.metering import LLMBudgetError, MeteredProvider
from helpdesk.agent.llm.pricing import PriceTable
from helpdesk.agent.llm.provider import ChatProvider, LLMError
from helpdesk.agent.nodes.await_otp import EXPIRED, MESSAGE_INSTEAD, verification_event
from helpdesk.agent.nodes.common import AgentDeps, close_open_tool_calls, database_text
from helpdesk.agent.nodes.handoff import (
    HANDOFF_WITH_TICKET,
    REASON_INTERRUPTED,
    REASON_LLM_BUDGET,
    REASON_LLM_ERROR,
    REASON_RECURSION,
    REASON_USER_REQUESTED,
    escalate_conversation,
    requested_handoff_text,
    summarize_for_handoff,
)
from helpdesk.agent.prompts import load_system_prompt
from helpdesk.agent.state import GRAPH_RECURSION_LIMIT, OTP_INPUT
from helpdesk.agent.tools.registry import ToolRegistry
from helpdesk.core.db import conversation_lock, set_rls_context
from helpdesk.core.errors import DomainError
from helpdesk.core.logging import conversation_id_var
from helpdesk.core.run_context import RunContext
from helpdesk.models.conversations import Conversation
from helpdesk.models.enums import MessageRole, OtpStatus
from helpdesk.models.org import OtpChallenge
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import identity, tickets, trace
from helpdesk.services.context import build_action_context
from helpdesk.services.secret_filter import redact_secrets

logger = logging.getLogger(__name__)

EventCallback = Callable[[dict[str, Any]], None]

EMPTY_MESSAGE_REPLY = "Bạn chưa nhập nội dung. Bạn cần mình giúp gì?"
NO_PENDING_VERIFICATION_REPLY = "Hiện không có yêu cầu xác minh nào đang chờ mã."
WRONG_CODE_REPLY = "Mã chưa đúng. Bạn còn {attempts_left} lần thử."
APOLOGY = "Xin lỗi, hệ thống gặp sự cố khi xử lý yêu cầu của bạn. "
APOLOGY_WITHOUT_TICKET = APOLOGY + "Bạn vui lòng liên hệ trực tiếp bộ phận IT để được hỗ trợ."


_STREAM_MODES: list[StreamMode] = ["custom", "updates"]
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


class AgentRuntime:
    def __init__(
        self,
        run_context: RunContext,
        graph: GraphApp,
        policy: PolicyEngine,
        on_event: EventCallback | None = None,
    ) -> None:
        self._rc = run_context
        self._graph = graph
        self._policy = policy
        self._on_event = on_event
        # None waits for the lock for ever (terminal chat). The API sets a few seconds so that
        # parallel requests on one conversation answer ``conversation_busy`` instead of piling up.
        self.lock_timeout: float | None = None

    @contextmanager
    def _lock(self, conversation_id: int) -> Iterator[None]:
        """One turn at a time per conversation; log lines written meanwhile carry its id."""
        token = conversation_id_var.set(str(conversation_id))
        try:
            with conversation_lock(self._rc.engine, conversation_id, timeout=self.lock_timeout):
                yield
        finally:
            conversation_id_var.reset(token)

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
            shown = self._store_user_message(conversation_id, text)
            if self._waiting_for_otp(thread_id):
                status = MESSAGE_INSTEAD if self._code_is_live(conversation_id) else EXPIRED
                graph_input: Any = Command(resume={"status": status, "message": shown})
            else:
                self._close_interrupted_turn(conversation_id, self._config(thread_id))
                graph_input = {
                    "messages": [HumanMessage(shown)],
                    "conversation_id": conversation_id,
                }
            return self._run(conversation_id, thread_id, graph_input, events)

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
            waiting = self._waiting_for_otp(thread_id)
            if not waiting and self._pending_code_expiry(conversation_id) is None:
                return TurnResult(NO_PENDING_VERIFICATION_REPLY)
            outcome = self._verify(conversation_id, code)
            if outcome.status == "wrong_code":
                reply = WRONG_CODE_REPLY.format(attempts_left=outcome.attempts_left)
                return TurnResult(reply, OTP_INPUT)
            if waiting:
                graph_input: Any = Command(resume={"status": outcome.status})
            else:
                self._close_interrupted_turn(conversation_id, self._config(thread_id))
                graph_input = {
                    "messages": [verification_event(outcome.status)],
                    "conversation_id": conversation_id,
                }
            return self._run(conversation_id, thread_id, graph_input, events)

    def pending_ui_action(self, conversation_id: int) -> str | None:
        """``otp_input`` while a code can be entered, so a reloaded page can show the box."""
        if self._waiting_for_otp(self._thread_id(conversation_id)):
            return OTP_INPUT
        return self._code_box(conversation_id)

    def request_human(self, conversation_id: int) -> HumanHandoff:
        """The "talk to a technician" button (FR-CHAT-03): flag or open the handoff ticket as the
        person and record the answer in the history. A second press changes nothing.

        While the thread waits for an OTP the answer stays out of the graph state, because
        writing to it would drop the wait; the next turn then resumes as usual.
        """
        with self._lock(conversation_id):
            thread_id = self._thread_id(conversation_id)
            config = self._config(thread_id)
            messages = self._graph.get_state(config).values.get("messages", [])
            ticket = self._handoff_ticket(
                conversation_id, summarize_for_handoff(messages, REASON_USER_REQUESTED)
            )
            text = requested_handoff_text(ticket)
            with self._rc.session_factory() as session:
                trace.add_message(
                    session,
                    self._rc.clock,
                    conversation_id,
                    role=MessageRole.ASSISTANT,
                    content=text,
                )
                session.commit()
            if not self._waiting_for_otp(thread_id):
                self._close_interrupted_turn(conversation_id, config)
                self._graph.update_state(
                    config, {"messages": [AIMessage(text)], "reply": text}, as_node="finalize"
                )
            number = ticket.get("ticket_number") if ticket is not None else None
            return HumanHandoff(text, number)

    def _handoff_ticket(self, conversation_id: int, summary: str) -> dict[str, Any] | None:
        rc = self._rc
        with rc.session_factory() as session:
            ctx = build_action_context(
                session,
                conversation_id,
                channel=_PORTAL,
                policy_mode=rc.settings.policy_mode,
                request_id=f"{conversation_id}:handoff",
            )
            set_rls_context(
                session,
                authenticated=ctx.identity_level == "authenticated",
                department=ctx.department_code,
                role=ctx.role,
            )
            result = tickets.escalate_to_human(
                session,
                ctx,
                summary=summary,
                reason=REASON_USER_REQUESTED,
                policy=self._policy,
                clock=rc.clock,
            )
            session.commit()
        return result.data if result.ok else None

    def _config(self, thread_id: str) -> Any:
        # Only the thread id is configurable: other keys are copied into checkpoint metadata.
        return {"configurable": {"thread_id": thread_id}, "recursion_limit": GRAPH_RECURSION_LIMIT}

    def _thread_id(self, conversation_id: int) -> str:
        with self._rc.session_factory() as session:
            conversation = session.get(Conversation, conversation_id)
            if conversation is None:
                raise DomainError("conversation_not_found", "Không tìm thấy hội thoại.")
            return conversation.public_id

    def _store_user_message(self, conversation_id: int, text: str) -> str:
        with self._rc.session_factory() as session:
            redaction = redact_secrets(
                session,
                conversation_id,
                text,
                clock=self._rc.clock,
                secret=self._rc.settings.app_secret_key.get_secret_value(),
            )
            trace.add_message(
                session,
                self._rc.clock,
                conversation_id,
                role=MessageRole.USER,
                content=database_text(redaction.text),
            )
            session.commit()
        return redaction.text

    def _waiting_for_otp(self, thread_id: str) -> bool:
        # New input sent to a thread that waits on interrupt() silently drops the wait.
        return bool(self._graph.get_state(self._config(thread_id)).interrupts)

    def _close_interrupted_turn(self, conversation_id: int, config: Any) -> None:
        """A process that died mid-turn may leave tool calls without a result in the history,
        which the LLM API rejects from then on. Answer them before adding the new message."""
        messages = self._graph.get_state(config).values.get("messages", [])
        with self._rc.session_factory() as session:
            closing = close_open_tool_calls(
                session, self._rc.clock, conversation_id, messages, REASON_INTERRUPTED
            )
            session.commit()
        if closing:
            self._graph.update_state(config, {"messages": closing, "reply": ""}, as_node="finalize")

    def _pending_code_expiry(self, conversation_id: int) -> datetime | None:
        with self._rc.session_factory() as session:
            return session.scalar(
                select(OtpChallenge.expires_at)
                .where(
                    OtpChallenge.conversation_id == conversation_id,
                    OtpChallenge.status == OtpStatus.PENDING.value,
                )
                .order_by(OtpChallenge.id.desc())
                .limit(1)
            )

    def _code_is_live(self, conversation_id: int) -> bool:
        expires_at = self._pending_code_expiry(conversation_id)
        return expires_at is not None and self._rc.clock.now() < expires_at

    def _code_box(self, conversation_id: int) -> str | None:
        return OTP_INPUT if self._code_is_live(conversation_id) else None

    def _verify(self, conversation_id: int, code: str) -> identity.VerifyResult:
        rc = self._rc
        with rc.session_factory() as session:
            ctx = build_action_context(
                session,
                conversation_id,
                channel=_PORTAL,
                policy_mode=rc.settings.policy_mode,
                request_id=f"{conversation_id}:otp",
            )
            set_rls_context(
                session,
                authenticated=ctx.identity_level == "authenticated",
                department=ctx.department_code,
                role=ctx.role,
            )
            outcome = identity.verify_otp(
                session,
                ctx,
                code,
                clock=rc.clock,
                secret=rc.settings.app_secret_key.get_secret_value(),
            )
            session.commit()
        return outcome

    def _run(
        self, conversation_id: int, thread_id: str, graph_input: Any, events: _Events
    ) -> TurnResult:
        config = self._config(thread_id)
        try:
            for _namespace, mode, data in self._graph.stream(
                graph_input,
                config,
                context=self._rc,
                durability="sync",
                stream_mode=_STREAM_MODES,
                subgraphs=True,
            ):
                if mode == "custom" and isinstance(data, dict):
                    events.add(data)
        except LLMBudgetError as error:
            return self._recover(conversation_id, config, REASON_LLM_BUDGET, events, error)
        except LLMError as error:
            return self._recover(conversation_id, config, REASON_LLM_ERROR, events, error)
        except GraphRecursionError as error:
            return self._recover(conversation_id, config, REASON_RECURSION, events, error)
        return self._result(conversation_id, config, events)

    def _result(self, conversation_id: int, config: Any, events: _Events) -> TurnResult:
        state = self._graph.get_state(config)
        if state.interrupts:
            return TurnResult(None, OTP_INPUT, tuple(events.collected))
        return TurnResult(
            state.values.get("reply"), self._code_box(conversation_id), tuple(events.collected)
        )

    def _recover(
        self, conversation_id: int, config: Any, reason: str, events: _Events, error: Exception
    ) -> TurnResult:
        """End a turn that cannot go on, leaving the thread usable for the next one.

        The thread stopped in the middle of a step, possibly right after an assistant message
        with tool calls. Answering every open call, adding the apology and writing it as if
        ``finalize`` had run closes the turn (spike, ADR-017 item 3). The human-handoff ticket
        is idempotent, so repeated failures do not pile up tickets.
        """
        # The type only: the text of an LLM error may repeat what the user wrote.
        logger.warning("turn given up", extra={"reason": reason, "error": type(error).__name__})
        rc = self._rc
        messages = self._graph.get_state(config).values.get("messages", [])
        with rc.session_factory() as session:
            closing = close_open_tool_calls(session, rc.clock, conversation_id, messages, reason)
            session.commit()
        ticket = escalate_conversation(
            rc,
            self._policy,
            conversation_id,
            summary=summarize_for_handoff(messages, reason),
            reason=reason,
        )
        text = (
            APOLOGY + HANDOFF_WITH_TICKET.format(ticket_number=ticket["ticket_number"])
            if ticket is not None and "ticket_number" in ticket
            else APOLOGY_WITHOUT_TICKET
        )
        with rc.session_factory() as session:
            trace.add_message(
                session, rc.clock, conversation_id, role=MessageRole.ASSISTANT, content=text
            )
            session.commit()
        self._graph.update_state(
            config,
            {"messages": [*closing, AIMessage(text)], "reply": text, "pending_ui": None},
            as_node="finalize",
        )
        return TurnResult(text, self._code_box(conversation_id), tuple(events.collected))


def metered_provider(
    run_context: RunContext, provider: ChatProvider, prices: PriceTable | None = None
) -> MeteredProvider:
    """The provider wrapped with cost metering. One instance per process: the agent and the
    document subgraph share it, so that both count against the same daily budget.

    ``prices`` default to the file named by ``Settings.llm_prices_path``.
    """
    settings = run_context.settings
    return MeteredProvider(
        provider,
        session_factory=run_context.session_factory,
        clock=run_context.clock,
        prices=prices or PriceTable.from_file(settings.llm_prices_path),
        model=settings.llm_model,
        thinking=settings.llm_thinking,
        daily_budget_usd=settings.llm_daily_budget_usd,
    )


def build_runtime(
    run_context: RunContext,
    *,
    metered: MeteredProvider,
    registry: ToolRegistry,
    checkpointer: BaseCheckpointSaver[Any],
    retry_policy: RetryPolicy | None = None,
    on_event: EventCallback | None = None,
) -> AgentRuntime:
    """Wire the tool gateway and the graph for one process."""
    policy = PolicyEngine(run_context.clock)
    deps = AgentDeps(
        metered,
        registry,
        ToolGateway(run_context, registry, policy),
        policy,
        load_system_prompt(),
    )
    graph = build_graph(deps, checkpointer, retry_policy=retry_policy)
    return AgentRuntime(run_context, graph, policy, on_event)
