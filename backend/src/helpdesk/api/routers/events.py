"""Server-sent events of one conversation (FR-CHAT-01, ADR-017 item 9).

The stream is independent of the request that causes a turn: it carries the progress events and
the final reply of any turn of the conversation (also the turn that resumes after an OTP), and
the outbox events of approvals. Outbox events carry their database id as the SSE ``id``, so a
reconnecting browser sends ``Last-Event-ID`` and misses nothing; watching never marks an event
delivered, that belongs to the agent reporting it in its next turn.
"""

import asyncio
import json
import re
from collections.abc import AsyncGenerator
from typing import Annotated, Any

from fastapi import APIRouter, Header, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from helpdesk.api.deps import AppCore, Core, Owned, OwnedConversation
from helpdesk.api.external_sessions import VERIFY_LIMIT
from helpdesk.services.conversation import events

router = APIRouter(prefix="/conversations", tags=["conversations"])

DEFAULT_EVENT = "message"
# ASCII digits only: str.isdigit() accepts characters such as superscript two that int() rejects.
_EVENT_ID = re.compile(r"[0-9]{1,18}")
KEEP_ALIVE_EVERY_POLLS = 15
RECONNECT_DELAY_MS = 3000
MAX_EVENT_ID = 10**18 - 1  # what ``_EVENT_ID`` accepts; fits BIGINT


def parse_last_event_id(value: str | None) -> int | None:
    """The id to resume after, or None for a missing or malformed header (treated as absent)."""
    if value is None or not _EVENT_ID.fullmatch(value):
        return None
    return int(value)


def format_event(data: dict[str, Any], event_id: int | None = None) -> str:
    name = str(data.get("type", DEFAULT_EVENT))
    lines = [f"event: {name}"]
    if event_id is not None:
        lines.append(f"id: {event_id}")
    lines.append(f"data: {json.dumps(data, ensure_ascii=False, default=str)}")
    return "\n".join(lines) + "\n\n"


def _read_outbox(
    core: AppCore, conversation_id: int, after_id: int | None
) -> list[tuple[int, Any]]:
    with core.rc.session_factory() as session:
        return [
            (row.id, {"type": row.kind, **row.payload})
            for row in events.list_for_stream(session, conversation_id, after_id=after_id)
        ]


def _latest_id(core: AppCore, conversation_id: int) -> int:
    with core.rc.session_factory() as session:
        return events.last_event_id(session, conversation_id)


async def event_stream(
    core: AppCore,
    conversation: OwnedConversation,
    after_id: int | None,
    *,
    seconds: float | None = None,
) -> AsyncGenerator[str, None]:
    """Events until ``seconds`` (else ``sse_max_seconds``) has passed, then the stream ends and
    the browser comes back with ``Last-Event-ID``. Progress is read from the hub; the outbox is
    polled."""
    subscription = core.hub.subscribe(conversation.public_id)
    clock = asyncio.get_running_loop().time
    deadline = clock() + (core.api.sse_max_seconds if seconds is None else seconds)
    idle_polls = 0
    try:
        yield f"retry: {RECONNECT_DELAY_MS}\n\n"
        cursor = after_id
        if cursor is None:
            # Baseline first: an event written between the two reads is then part of the second.
            baseline = await run_in_threadpool(_latest_id, core, conversation.id)
            unreported = await run_in_threadpool(_read_outbox, core, conversation.id, None)
            for event_id, data in unreported:
                yield format_event(data, event_id)
            cursor = max([baseline, *(event_id for event_id, _ in unreported)])
        while clock() < deadline:
            for event_id, data in await run_in_threadpool(
                _read_outbox, core, conversation.id, cursor
            ):
                yield format_event(data, event_id)
                cursor = event_id
            try:
                progress = await asyncio.wait_for(
                    subscription.queue.get(), min(core.api.sse_poll_seconds, deadline - clock())
                )
            except TimeoutError:
                idle_polls += 1
                if idle_polls % KEEP_ALIVE_EVERY_POLLS == 0:
                    yield ": keep-alive\n\n"
                continue
            yield format_event(progress)
    finally:
        subscription.close()


def _stream_seconds(request: Request, core: AppCore) -> float:
    """A stream opened with an external sign-in ends when that session is due to be verified
    again, so that it does not outlive it (FR-IDP-09); the reconnection is checked."""
    checked_at = getattr(request.state, "session_checked_at", None)
    if checked_at is None:
        return core.api.sse_max_seconds
    left = (checked_at + VERIFY_LIMIT - core.rc.clock.now()).total_seconds()
    return min(core.api.sse_max_seconds, max(left, 0.0))


@router.get(
    "/{public_id}/events",
    operation_id="conversations_events",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}, "description": "Event stream"}},
)
def watch_conversation(
    request: Request,
    conversation: Owned,
    core: Core,
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
    after_id: Annotated[
        int | None,
        Query(
            ge=0,
            le=MAX_EVENT_ID,
            description="Start after this outbox event id (``last_event_id`` of the conversation). "
            "Without it, a first connection gets the events the agent has not reported yet. "
            "The ``Last-Event-ID`` header of a reconnection wins over this parameter.",
        ),
    ] = None,
) -> StreamingResponse:
    """Progress of the turn, the reply, and approval results of this conversation.

    The frames are described by ``StreamEvent`` in the schema components."""
    from_header = parse_last_event_id(last_event_id)
    after_id = from_header if from_header is not None else after_id
    return StreamingResponse(
        event_stream(core, conversation, after_id, seconds=_stream_seconds(request, core)),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
