"""``AgentClient`` served over HTTP, ``/internal/v1`` (SERVICE_SPLIT section 5). Only Core calls
it, with the service key; this service does not check turn tokens, it holds no key to do so.

A turn runs in a thread of its own and writes its progress to a queue that the response reads.
A response that nobody reads any more therefore does not stop the turn, and the conversation
stays taken until the turn has ended.
"""

import logging
import queue
import threading
from collections.abc import Callable, Iterator
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Body, FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import TypeAdapter

from agent67.runtime import AgentRuntime
from helpdesk.contract.agent_client import (
    ConversationRecord,
    EventCallback,
    HistoryPage,
    Turn,
    TurnReply,
)
from helpdesk.contract.errors import TurnRejectedError
from helpdesk.core.logging import conversation_id_var, error_facts
from helpdesk.wire import protocol
from helpdesk.wire.server import (
    ServiceKeyMiddleware,
    add_frames,
    guarded,
    hide_request_bodies,
)

logger = logging.getLogger(__name__)

_FRAME = TypeAdapter(protocol.TurnFrame)
TurnCall = Callable[[AgentRuntime, EventCallback], TurnReply]


class BusyThreads:
    """One turn per conversation at a time. Core's lock already ensures it, except when Core
    lost a connection and the turn behind it is still running."""

    def __init__(self) -> None:
        self._taken: set[str] = set()
        self._guard = threading.Lock()

    def take(self, thread_id: str) -> None:
        with self._guard:
            if thread_id in self._taken:
                raise HTTPException(409, protocol.BUSY)
            self._taken.add(thread_id)

    def release(self, thread_id: str) -> None:
        with self._guard:
            self._taken.discard(thread_id)

    def require_free(self, thread_id: str) -> None:
        with self._guard:
            if thread_id in self._taken:
                raise HTTPException(409, protocol.BUSY)


class LazyRuntime:
    """Built at the first request that needs it: building asks Core for its tool list, and
    this service must be able to start before Core does."""

    def __init__(self, build: Callable[[], AgentRuntime]) -> None:
        self._build = build
        self._built: AgentRuntime | None = None
        self._guard = threading.Lock()

    def __call__(self) -> AgentRuntime:
        with self._guard:
            if self._built is None:
                self._built = self._build()
            return self._built


@dataclass(frozen=True)
class AgentService:
    """What the endpoints work with. Built at startup, or by a test."""

    service_key: str
    runtime: Callable[[], AgentRuntime]
    data_code: Callable[[], str | None]


def create_agent_app(
    service: AgentService | None = None,
    lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]] | None = None,
) -> FastAPI:
    """Without ``service`` the ``lifespan`` sets ``app.state.service``."""
    app = FastAPI(
        title="Agent 67 internal API",
        version=protocol.API_VERSION,
        lifespan=lifespan,
        openapi_url=None,
        docs_url=None,
        redoc_url=None,
    )
    if service is not None:
        app.state.service = service
    app.add_middleware(
        ServiceKeyMiddleware,
        key=lambda: app.state.service.service_key,
        open_paths=(protocol.PREFIX + protocol.AgentPath.HEALTH,),
    )
    hide_request_bodies(app)
    app.include_router(_turn_router(BusyThreads()), prefix=protocol.PREFIX)
    app.include_router(_reading_router(), prefix=protocol.PREFIX)
    add_frames(app, protocol.PREFIX + "/turns/", protocol.FRAME_MODELS)
    return app


def _service(request: Request) -> AgentService:
    return request.app.state.service


def _turn_router(busy: BusyThreads) -> APIRouter:
    router = APIRouter()

    @router.post(protocol.AgentPath.MESSAGE, response_class=StreamingResponse)
    def send_message(
        body: Annotated[protocol.MessageTurn, Body()], request: Request
    ) -> StreamingResponse:
        def call(runtime: AgentRuntime, on_event: EventCallback) -> TurnReply:
            return runtime.send_message(
                body.turn, body.text, code_is_live=body.code_is_live, on_event=on_event
            )

        return _stream_turn(_service(request), busy, body.turn, call)

    @router.post(protocol.AgentPath.CODE, response_class=StreamingResponse)
    def code_checked(
        body: Annotated[protocol.CodeTurn, Body()], request: Request
    ) -> StreamingResponse:
        def call(runtime: AgentRuntime, on_event: EventCallback) -> TurnReply:
            return runtime.code_checked(body.turn, body.status, on_event=on_event)

        return _stream_turn(_service(request), busy, body.turn, call)

    @router.post(protocol.AgentPath.HANDOFF, status_code=204)
    def note_handoff(body: Annotated[protocol.HandoffNote, Body()], request: Request) -> None:
        busy.take(body.turn.thread_id)
        try:
            with guarded():
                _service(request).runtime().note_handoff(body.turn, body.text)
        finally:
            busy.release(body.turn.thread_id)

    @router.post(protocol.AgentPath.AWAITS_CODE)
    def awaits_code(
        body: Annotated[protocol.ThreadRef, Body()], request: Request
    ) -> protocol.AwaitsCode:
        # Core asks before it uses up a code, so a turn still running must show here.
        busy.require_free(body.thread_id)
        with guarded():
            return protocol.AwaitsCode(_service(request).runtime().awaits_code(body.thread_id))

    return router


def _reading_router() -> APIRouter:
    router = APIRouter()

    @router.get(protocol.AgentPath.HEALTH)
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @router.get(protocol.AgentPath.HANDSHAKE)
    def handshake(request: Request) -> protocol.Handshake:
        with guarded():
            return protocol.Handshake(_service(request).data_code())

    @router.post(protocol.AgentPath.HISTORY)
    def history(body: Annotated[protocol.HistoryRequest, Body()], request: Request) -> HistoryPage:
        with guarded():
            return (
                _service(request)
                .runtime()
                .history(
                    body.conversation_id, body.scope, limit=body.limit, before_seq=body.before_seq
                )
            )

    @router.get(protocol.AgentPath.RECORD)
    def record_of(conversation_id: int, request: Request) -> ConversationRecord:
        with guarded():
            return _service(request).runtime().record_of(conversation_id)

    @router.post(protocol.AgentPath.SPEND)
    def spend_of(
        body: Annotated[protocol.SpendRequest, Body()], request: Request
    ) -> protocol.Spend:
        with guarded():
            return protocol.Spend(_service(request).runtime().spend_of(body.conversation_ids))

    @router.post(protocol.AgentPath.READABLE)
    def readable_documents(
        body: Annotated[protocol.ScopeRequest, Body()], request: Request
    ) -> protocol.ReadableDocuments:
        with guarded():
            codes = _service(request).runtime().readable_documents(body.scope)
            return protocol.ReadableDocuments(sorted(codes))

    return router


def _stream_turn(
    service: AgentService, busy: BusyThreads, turn: Turn, call: TurnCall
) -> StreamingResponse:
    busy.take(turn.thread_id)
    frames: queue.Queue[protocol.TurnFrame] = queue.Queue()

    def work() -> None:
        conversation_id_var.set(str(turn.conversation_id))
        try:
            last: protocol.TurnFrame = protocol.ReplyFrame(
                call(service.runtime(), lambda event: frames.put(protocol.EventFrame(event)))
            )
        except TurnRejectedError:
            last = protocol.ErrorFrame(protocol.TURN_REJECTED)
        except Exception as error:
            logger.error("turn failed", extra=error_facts(error))
            last = protocol.ErrorFrame("unavailable")
        finally:
            # Before the answer leaves: the next turn may arrive as soon as Core has read it.
            busy.release(turn.thread_id)
        frames.put(last)

    threading.Thread(target=work, name="agent-turn", daemon=True).start()
    return StreamingResponse(_lines(frames), media_type=protocol.NDJSON)


def _lines(frames: "queue.Queue[protocol.TurnFrame]") -> Iterator[bytes]:
    while True:
        try:
            frame = frames.get(timeout=protocol.HEARTBEAT_SECONDS)
        except queue.Empty:
            frame = protocol.HeartbeatFrame()
        yield _FRAME.dump_json(frame) + b"\n"
        if isinstance(frame, protocol.ReplyFrame | protocol.ErrorFrame):
            return
