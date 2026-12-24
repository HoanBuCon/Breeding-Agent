"""``AgentClient`` answered in this process: the only way into the graph (AGENT_AND_POLICY
section 6).

Core holds the conversation lock and has stripped secrets before any of these methods runs. What
is left for Agent 67: the check for a pending OTP prompt before choosing between new input and
resume, the history, and the repair of the thread when a turn dies.
"""

import logging
from collections.abc import Sequence
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.errors import GraphRecursionError
from langgraph.types import Command, RetryPolicy, StreamMode
from sqlalchemy import select

from agent67 import history
from agent67.context import GraphContext
from agent67.doc_qa import DocQa, DocQaProviders
from agent67.graph import GraphApp, build_graph
from agent67.knowledge import acl, citations
from agent67.llm.metering import LLMBudgetError, MeteredProvider
from agent67.llm.pricing import PriceTable
from agent67.llm.provider import ChatProvider, LLMError
from agent67.models.documents import Document
from agent67.models.enums import LlmPurpose
from agent67.nodes.await_otp import EXPIRED, MESSAGE_INSTEAD, verification_event
from agent67.nodes.citations import cited_refs
from agent67.nodes.common import AgentDeps, close_open_tool_calls
from agent67.nodes.handoff import HANDOFF_WITH_TICKET
from agent67.prompts import load_system_prompt
from agent67.state import GRAPH_RECURSION_LIMIT
from helpdesk.contract.agent_client import (
    ConversationRecord,
    DocumentScope,
    EventCallback,
    HistoryPage,
    LlmSpend,
    ShownMessage,
    Turn,
    TurnReply,
)
from helpdesk.contract.core_client import CoreClient
from helpdesk.contract.enums import MessageRole
from helpdesk.contract.handoff import (
    REASON_CONVERSATION_BUDGET,
    REASON_INTERRUPTED,
    REASON_LLM_BUDGET,
    REASON_LLM_ERROR,
    REASON_RECURSION,
)
from helpdesk.core.db import database_text
from helpdesk.core.run_context import AgentRunContext

logger = logging.getLogger(__name__)

APOLOGY = "Xin lỗi, hệ thống gặp sự cố khi xử lý yêu cầu của bạn. "
APOLOGY_WITHOUT_TICKET = APOLOGY + "Bạn vui lòng liên hệ trực tiếp bộ phận IT để được hỗ trợ."
CONVERSATION_FULL = "Cuộc trò chuyện này đã đạt giới hạn độ dài nên mình không xử lý tiếp được. "
CONVERSATION_FULL_WITH_TICKET = CONVERSATION_FULL + (
    "Mình đã chuyển cho kỹ thuật viên IT, số ticket của bạn là {ticket_number}. "
    "Nếu có việc khác, bạn vui lòng mở cuộc trò chuyện mới."
)
CONVERSATION_FULL_WITHOUT_TICKET = CONVERSATION_FULL + (
    "Bạn vui lòng mở cuộc trò chuyện mới hoặc liên hệ trực tiếp bộ phận IT."
)

_STREAM_MODES: list[StreamMode] = ["custom", "updates"]


class AgentRuntime:
    def __init__(self, run_context: AgentRunContext, graph: GraphApp, core: CoreClient) -> None:
        self._rc = run_context
        self._graph = graph
        self._core = core

    def send_message(
        self, turn: Turn, text: str, *, code_is_live: bool, on_event: EventCallback
    ) -> TurnReply:
        self._store(turn.conversation_id, MessageRole.USER, database_text(text))
        if self._is_over_budget(turn.conversation_id):
            return self._refuse_turn(turn, [HumanMessage(text)])
        if self.awaits_code(turn.thread_id):
            status = MESSAGE_INSTEAD if code_is_live else EXPIRED
            graph_input: Any = Command(resume={"status": status, "message": text})
        else:
            self._close_interrupted_turn(turn)
            graph_input = {
                "messages": [HumanMessage(text)],
                "conversation_id": turn.conversation_id,
            }
        return self._run(turn, graph_input, on_event)

    def code_checked(self, turn: Turn, status: str, *, on_event: EventCallback) -> TurnReply:
        if self.awaits_code(turn.thread_id):
            # The rest of the turn that asked for the code: a turn is never cut in the middle.
            graph_input: Any = Command(resume={"status": status})
        elif self._is_over_budget(turn.conversation_id):
            return self._refuse_turn(turn, [verification_event(status)])
        else:
            self._close_interrupted_turn(turn)
            graph_input = {
                "messages": [verification_event(status)],
                "conversation_id": turn.conversation_id,
            }
        return self._run(turn, graph_input, on_event)

    def note_handoff(self, turn: Turn, text: str) -> None:
        """While the thread waits for an OTP the answer stays out of the graph state, because
        writing to it would drop the wait; the next turn then resumes as usual."""
        self._store(turn.conversation_id, MessageRole.ASSISTANT, text)
        if not self.awaits_code(turn.thread_id):
            self._close_interrupted_turn(turn)
            self._graph.update_state(
                self._config(turn.thread_id),
                {"messages": [AIMessage(text)], "reply": text},
                as_node="finalize",
            )

    def awaits_code(self, thread_id: str) -> bool:
        # New input sent to a thread that waits on interrupt() silently drops the wait.
        return bool(self._graph.get_state(self._config(thread_id)).interrupts)

    def history(
        self,
        conversation_id: int,
        scope: DocumentScope,
        *,
        limit: int,
        before_seq: int | None = None,
    ) -> HistoryPage:
        with self._rc.session_factory() as session:
            rows, has_more = history.shown_messages(
                session, conversation_id, limit=limit, before_seq=before_seq
            )
            refs_of = {
                row.seq: cited_refs(row.content)
                for row in rows
                if row.role == MessageRole.ASSISTANT.value
            }
            found = citations.resolve(
                session, scope, [ref for refs in refs_of.values() for ref in refs]
            )
        messages = tuple(
            ShownMessage(
                row.seq,
                row.role,
                row.content,
                row.created_at,
                tuple(found[ref] for ref in refs_of.get(row.seq, ()) if ref in found),
            )
            for row in rows
        )
        return HistoryPage(messages, has_more)

    def record_of(self, conversation_id: int) -> ConversationRecord:
        with self._rc.session_factory() as session:
            return history.record_of(session, conversation_id)

    def spend_of(self, conversation_ids: Sequence[int]) -> dict[int, LlmSpend]:
        with self._rc.session_factory() as session:
            return history.spend_of(session, conversation_ids)

    def readable_documents(self, scope: DocumentScope) -> frozenset[str]:
        with self._rc.session_factory() as session:
            allowed = acl.allowed_document_ids(session, scope)
            return frozenset(session.scalars(select(Document.code).where(Document.id.in_(allowed))))

    def _config(self, thread_id: str) -> Any:
        # Only the thread id is configurable: other keys are copied into checkpoint metadata.
        return {"configurable": {"thread_id": thread_id}, "recursion_limit": GRAPH_RECURSION_LIMIT}

    def _store(self, conversation_id: int, role: MessageRole, content: str) -> None:
        with self._rc.session_factory() as session:
            history.add_message(
                session, self._rc.clock, conversation_id, role=role, content=content
            )
            session.commit()

    def _messages(self, thread_id: str) -> Any:
        return self._graph.get_state(self._config(thread_id)).values.get("messages", [])

    def _close_calls(self, turn: Turn, reason: str) -> list[Any]:
        messages = self._messages(turn.thread_id)
        with self._rc.session_factory() as session:
            closing = close_open_tool_calls(
                session,
                self._rc.clock,
                self._core,
                turn.token,
                turn.conversation_id,
                messages,
                reason,
            )
            session.commit()
        return closing

    def _is_over_budget(self, conversation_id: int) -> bool:
        """Asked before a turn starts (ADR-017 item 10): a running turn keeps its own limit."""
        with self._rc.session_factory() as session:
            used = history.conversation_input_tokens(session, conversation_id)
        return used >= self._rc.settings.llm_conversation_token_budget

    def _refuse_turn(self, turn: Turn, incoming: list[Any]) -> TurnReply:
        """A turn that may not call the model: a technician takes over (NFR-COST-01)."""
        logger.info("turn refused", extra={"reason": REASON_CONVERSATION_BUDGET})
        closing = self._close_calls(turn, REASON_CONVERSATION_BUDGET)
        number = self._core.escalate(turn.token, REASON_CONVERSATION_BUDGET)
        text = (
            CONVERSATION_FULL_WITHOUT_TICKET
            if number is None
            else CONVERSATION_FULL_WITH_TICKET.format(ticket_number=number)
        )
        return self._end_turn(turn, [*closing, *incoming], text)

    def _end_turn(self, turn: Turn, messages: list[Any], text: str) -> TurnReply:
        """Answer without the graph, writing the thread as if ``finalize`` had run."""
        self._store(turn.conversation_id, MessageRole.ASSISTANT, text)
        self._graph.update_state(
            self._config(turn.thread_id),
            {
                "messages": [*messages, AIMessage(text)],
                "conversation_id": turn.conversation_id,
                "reply": text,
                "pending_ui": None,
            },
            as_node="finalize",
        )
        return TurnReply(text)

    def _close_interrupted_turn(self, turn: Turn) -> None:
        """A process that died mid-turn may leave tool calls without a result in the history,
        which the LLM API rejects from then on. Answer them before adding the new message."""
        closing = self._close_calls(turn, REASON_INTERRUPTED)
        if closing:
            self._graph.update_state(
                self._config(turn.thread_id),
                {"messages": closing, "reply": ""},
                as_node="finalize",
            )

    def _run(self, turn: Turn, graph_input: Any, on_event: EventCallback) -> TurnReply:
        config = self._config(turn.thread_id)
        try:
            for _namespace, mode, data in self._graph.stream(
                graph_input,
                config,
                context=GraphContext(self._rc, turn),
                durability="sync",
                stream_mode=_STREAM_MODES,
                subgraphs=True,
            ):
                if mode == "custom" and isinstance(data, dict):
                    on_event(data)
        except LLMBudgetError as error:
            return self._recover(turn, REASON_LLM_BUDGET, error)
        except LLMError as error:
            return self._recover(turn, REASON_LLM_ERROR, error)
        except GraphRecursionError as error:
            return self._recover(turn, REASON_RECURSION, error)
        state = self._graph.get_state(config)
        if state.interrupts:
            return TurnReply(None, awaiting_code=True)
        return TurnReply(state.values.get("reply"))

    def _recover(self, turn: Turn, reason: str, error: Exception) -> TurnReply:
        """End a turn that cannot go on, leaving the thread usable for the next one.

        The thread stopped in the middle of a step, possibly right after an assistant message
        with tool calls. Answering every open call, adding the apology and writing it as if
        ``finalize`` had run closes the turn (spike, ADR-017 item 3). The human-handoff ticket
        is idempotent, so repeated failures do not pile up tickets.
        """
        # The type only: the text of an LLM error may repeat what the user wrote.
        logger.warning("turn given up", extra={"reason": reason, "error": type(error).__name__})
        closing = self._close_calls(turn, reason)
        number = self._core.escalate(turn.token, reason)
        text = (
            APOLOGY_WITHOUT_TICKET
            if number is None
            else APOLOGY + HANDOFF_WITH_TICKET.format(ticket_number=number)
        )
        return self._end_turn(turn, closing, text)


def metered_provider(
    run_context: AgentRunContext, provider: ChatProvider, prices: PriceTable | None = None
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


def build_doc_qa(metered: MeteredProvider, rc: AgentRunContext) -> DocQa:
    """The document subgraph with each LLM step metered under its own purpose and node name."""

    def tagged(purpose: LlmPurpose, graph_node: str) -> ChatProvider:
        return metered.bind(purpose=purpose, conversation_id=None, graph_node=graph_node)

    providers = DocQaProviders(
        decompose=tagged(LlmPurpose.DOC_QA_DECOMPOSE, "doc_qa.decompose"),
        rewrite=tagged(LlmPurpose.DOC_QA_REWRITE, "doc_qa.rewrite"),
        generate=tagged(LlmPurpose.DOC_QA_GENERATE, "doc_qa"),
    )
    return DocQa(providers, rc)


def build_runtime(
    run_context: AgentRunContext,
    *,
    core: CoreClient,
    metered: MeteredProvider,
    checkpointer: BaseCheckpointSaver[Any],
    retry_policy: RetryPolicy | None = None,
    doc_qa: DocQa | None = None,
) -> AgentRuntime:
    """Wire the graph for one process. ``doc_qa`` defaults to the settings' document subgraph."""
    deps = AgentDeps(
        metered,
        core,
        core.catalogue(),
        doc_qa or build_doc_qa(metered, run_context),
        load_system_prompt(),
    )
    graph = build_graph(deps, checkpointer, retry_policy=retry_policy)
    return AgentRuntime(run_context, graph, core)
