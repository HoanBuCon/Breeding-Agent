"""``CoreClient`` over HTTP: what Agent 67 uses when it is a service of its own. The turn token
travels in the body of each call; Core takes the conversation and the identity from it."""

from collections.abc import Sequence

from helpdesk.contract.core_client import AskedCall, TurnStart
from helpdesk.contract.tools import (
    BatchResult,
    LookupNeeded,
    Lookups,
    ToolCall,
    ToolInfo,
    ToolResult,
)
from helpdesk.wire import client, protocol


class HttpCoreClient:
    def __init__(self, service: client.ServiceClient) -> None:
        self._service = service

    def catalogue(self) -> tuple[ToolInfo, ...]:
        path = protocol.CorePath.CATALOGUE
        return tuple(self._service.call("GET", path, protocol.Catalogue).tools)

    def begin(self, token: str, text: str | None) -> TurnStart:
        body = protocol.TurnText(token, text)
        return self._service.call("POST", protocol.CorePath.BEGIN, TurnStart, body)

    def acknowledge(self, token: str, event_ids: Sequence[int]) -> None:
        body = protocol.Acknowledge(token, list(event_ids))
        self._service.tell(protocol.CorePath.ACKNOWLEDGE, body)

    def execute_batch(
        self,
        token: str,
        message_id: int,
        calls: Sequence[ToolCall],
        *,
        writes_left: int,
        doc_calls_left: int,
        lookups: Lookups | None = None,
    ) -> BatchResult | LookupNeeded:
        body = protocol.BatchRequest(
            token,
            message_id,
            list(calls),
            writes_left,
            doc_calls_left,
            None if lookups is None else dict(lookups),
        )
        reply = self._service.call("POST", protocol.CorePath.EXECUTE, protocol.BatchReply, body)
        answer = reply.batch or reply.lookup_needed
        if answer is None:
            raise client.unavailable()
        return answer

    def recorded_results(self, token: str, asked: Sequence[AskedCall]) -> list[ToolResult | None]:
        body = protocol.RecordedRequest(token, list(asked))
        path = protocol.CorePath.RECORDED
        return self._service.call("POST", path, protocol.Recorded, body).results

    def escalate(self, token: str, reason: str) -> str | None:
        body = protocol.Escalate(token, reason)
        path = protocol.CorePath.ESCALATE
        return self._service.call("POST", path, protocol.Escalated, body).ticket_number

    def release_answer(self, token: str, text: str, rejected_refs: Sequence[str]) -> str:
        body = protocol.Release(token, text, list(rejected_refs))
        return self._service.call("POST", protocol.CorePath.RELEASE, protocol.Released, body).text
