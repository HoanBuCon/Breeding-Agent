"""The calls Agent 67 makes back into Core, ``/internal/v1`` (SERVICE_SPLIT section 5). An
application of its own, mounted only when Core reaches Agent 67 over HTTP: no cookies, no CSRF
header, not part of the public API. Every request needs the service key, and every turn call the
token of an open turn.

The calls run in threads of their own. The chat requests that wait for Agent 67 occupy the
server's ordinary threads; sharing them would let enough turns block each other for good.
"""

from collections.abc import Callable
from typing import Annotated

from anyio import CapacityLimiter, to_thread
from fastapi import APIRouter, Body, FastAPI

from helpdesk.contract.core_client import CoreClient, TurnStart
from helpdesk.contract.tools import LookupNeeded
from helpdesk.wire import protocol
from helpdesk.wire.server import ServiceKeyMiddleware, guarded, hide_request_bodies

CALLBACK_THREADS = 8


def create_core_internal_app(core: CoreClient, service_key: str) -> FastAPI:
    app = FastAPI(
        title="Core internal API",
        version=protocol.API_VERSION,
        openapi_url=None,
        docs_url=None,
        redoc_url=None,
    )
    app.add_middleware(ServiceKeyMiddleware, key=lambda: service_key)
    hide_request_bodies(app)
    app.include_router(_router(core), prefix=protocol.VERSION_PREFIX)
    return app


def _router(core: CoreClient) -> APIRouter:
    router = APIRouter()
    threads = CapacityLimiter(CALLBACK_THREADS)

    async def run[T](call: Callable[[], T]) -> T:
        def answer() -> T:
            with guarded():
                return call()

        return await to_thread.run_sync(answer, limiter=threads)

    @router.get(protocol.CorePath.CATALOGUE)
    async def catalogue() -> protocol.Catalogue:
        return await run(lambda: protocol.Catalogue(list(core.catalogue())))

    @router.post(protocol.CorePath.BEGIN)
    async def begin(body: Annotated[protocol.TurnText, Body()]) -> TurnStart:
        return await run(lambda: core.begin(body.token, body.text))

    @router.post(protocol.CorePath.ACKNOWLEDGE, status_code=204)
    async def acknowledge(body: Annotated[protocol.Acknowledge, Body()]) -> None:
        await run(lambda: core.acknowledge(body.token, body.event_ids))

    @router.post(protocol.CorePath.EXECUTE)
    async def execute_batch(
        body: Annotated[protocol.BatchRequest, Body()],
    ) -> protocol.BatchReply:
        def call() -> protocol.BatchReply:
            answer = core.execute_batch(
                body.token,
                body.message_id,
                body.calls,
                writes_left=body.writes_left,
                doc_calls_left=body.doc_calls_left,
                lookups=body.lookups,
            )
            if isinstance(answer, LookupNeeded):
                return protocol.BatchReply(lookup_needed=answer)
            return protocol.BatchReply(batch=answer)

        return await run(call)

    @router.post(protocol.CorePath.RECORDED)
    async def recorded_results(
        body: Annotated[protocol.RecordedRequest, Body()],
    ) -> protocol.Recorded:
        return await run(lambda: protocol.Recorded(core.recorded_results(body.token, body.asked)))

    @router.post(protocol.CorePath.ESCALATE)
    async def escalate(body: Annotated[protocol.Escalate, Body()]) -> protocol.Escalated:
        return await run(lambda: protocol.Escalated(core.escalate(body.token, body.reason)))

    @router.post(protocol.CorePath.RELEASE)
    async def release_answer(body: Annotated[protocol.Release, Body()]) -> protocol.Released:
        return await run(
            lambda: protocol.Released(
                core.release_answer(body.token, body.text, body.rejected_refs)
            )
        )

    return router
