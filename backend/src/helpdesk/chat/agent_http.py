"""``AgentClient`` over HTTP: what Core uses when Agent 67 is a service of its own.

Before the first call that succeeds, both sides compare the mark of their data: Agent 67 keeps
its history by conversation number, so data of another Core database must not be used.
"""

import logging
from collections.abc import Callable, Sequence

from helpdesk.contract.agent_client import (
    ConversationRecord,
    DocumentScope,
    EventCallback,
    HistoryPage,
    LlmSpend,
    Turn,
    TurnReply,
)
from helpdesk.contract.errors import TurnRejectedError
from helpdesk.wire import client, protocol

logger = logging.getLogger(__name__)


class HttpAgentClient:
    def __init__(self, service: client.ServiceClient, data_code: Callable[[], str | None]) -> None:
        self._service = service
        self._data_code = data_code
        self._same_data = False

    def send_message(
        self, turn: Turn, text: str, *, code_is_live: bool, on_event: EventCallback
    ) -> TurnReply:
        body = protocol.MessageTurn(turn, text, code_is_live)
        return self._turn(protocol.AgentPath.MESSAGE, body, on_event)

    def code_checked(self, turn: Turn, status: str, *, on_event: EventCallback) -> TurnReply:
        return self._turn(protocol.AgentPath.CODE, protocol.CodeTurn(turn, status), on_event)

    def note_handoff(self, turn: Turn, text: str) -> None:
        self._require_same_data()
        self._service.tell(protocol.AgentPath.HANDOFF, protocol.HandoffNote(turn, text))

    def awaits_code(self, thread_id: str) -> bool:
        return self._ask(
            protocol.AgentPath.AWAITS_CODE, protocol.AwaitsCode, protocol.ThreadRef(thread_id)
        ).awaiting

    def history(
        self,
        conversation_id: int,
        scope: DocumentScope,
        *,
        limit: int,
        before_seq: int | None = None,
    ) -> HistoryPage:
        body = protocol.HistoryRequest(conversation_id, scope, limit, before_seq)
        return self._ask(protocol.AgentPath.HISTORY, HistoryPage, body)

    def record_of(self, conversation_id: int) -> ConversationRecord:
        self._require_same_data()
        path = protocol.AgentPath.RECORD.format(conversation_id=int(conversation_id))
        return self._service.call("GET", path, ConversationRecord)

    def spend_of(self, conversation_ids: Sequence[int]) -> dict[int, LlmSpend]:
        body = protocol.SpendRequest(list(conversation_ids))
        return self._ask(protocol.AgentPath.SPEND, protocol.Spend, body).by_conversation

    def readable_documents(self, scope: DocumentScope) -> frozenset[str]:
        body = protocol.ScopeRequest(scope)
        answer = self._ask(protocol.AgentPath.READABLE, protocol.ReadableDocuments, body)
        return frozenset(answer.codes)

    def _ask[T](self, path: str, reply: type[T], body: object) -> T:
        self._require_same_data()
        return self._service.call("POST", path, reply, body)

    def _turn(self, path: str, body: object, on_event: EventCallback) -> TurnReply:
        self._require_same_data()
        for line in self._service.lines(path, body):
            frame: protocol.TurnFrame = client.decode(protocol.TaggedTurnFrame, line)
            if isinstance(frame, protocol.EventFrame):
                on_event(frame.event)
            elif isinstance(frame, protocol.ReplyFrame):
                return frame.reply
            elif isinstance(frame, protocol.ErrorFrame):
                if frame.code == protocol.TURN_REJECTED:
                    raise TurnRejectedError(frame.code, "Lượt xử lý không còn hiệu lực.")
                raise client.unavailable()
        # The stream ended without an answer.
        raise client.unavailable()

    def _require_same_data(self) -> None:
        if self._same_data:
            return
        theirs = self._service.call("GET", protocol.AgentPath.HANDSHAKE, protocol.Handshake)
        ours = self._data_code()
        if ours is None or theirs.data_code != ours:
            logger.error(
                "Agent 67 holds data of another Core database; it is not used. Rebuild both "
                "databases together with helpdesk-admin reset-db"
            )
            raise client.unavailable()
        self._same_data = True
