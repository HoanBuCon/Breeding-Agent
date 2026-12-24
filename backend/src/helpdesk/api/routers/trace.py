"""The conversation trace for IT admins (FR-AUD-03 P2, UR-E2): a filtered, paged list of
conversations and the timeline of one. Every endpoint needs the ``it_admin`` role; the service
checks it again."""

from typing import Annotated

from fastapi import APIRouter, Path, Query, Request

from helpdesk.api.deps import Admin, Core, portal_context, transaction
from helpdesk.api.params import CODE_PATTERN, DEFAULT_PAGE_SIZE, MAX_CODE_CHARS, Limit, Offset
from helpdesk.api.schemas.common import NO_CONTROL_CHARACTERS
from helpdesk.api.schemas.trace import TraceDetail, TraceList
from helpdesk.services.oversight import conversation_trace
from helpdesk.services.oversight.conversation_trace import TraceFilter

router = APIRouter(prefix="/desk/trace", tags=["trace"])


Code = Annotated[str | None, Query(max_length=MAX_CODE_CHARS, pattern=CODE_PATTERN)]


@router.get("", operation_id="trace_list", response_model=TraceList)
def list_conversations(
    request: Request,
    core: Core,
    user: Admin,
    ticket: Code = None,
    employee: Code = None,
    conversation: Annotated[
        str | None, Query(max_length=MAX_CODE_CHARS, pattern=NO_CONTROL_CHARACTERS)
    ] = None,
    blocked: Annotated[bool, Query(description="Only those with a call a rule stopped")] = False,
    limit: Limit = DEFAULT_PAGE_SIZE,
    offset: Offset = 0,
):
    """Conversations, newest first."""
    flt = TraceFilter(ticket, employee, conversation, blocked)
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        rows, total = conversation_trace.list_conversations(
            session, ctx, core.chat.agent, flt, limit=limit, offset=offset
        )
        return TraceList.model_validate({"items": rows, "total": total})


@router.get("/{public_id}", operation_id="trace_get", response_model=TraceDetail)
def get_trace(
    request: Request,
    core: Core,
    user: Admin,
    public_id: Annotated[str, Path(max_length=MAX_CODE_CHARS, pattern=NO_CONTROL_CHARACTERS)],
    limit: Limit = conversation_trace.DEFAULT_TURNS_PER_PAGE,
    offset: Offset = 0,
):
    """The timeline of one conversation, a page of turns at a time, oldest first."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        found = conversation_trace.get_trace(
            session, core.rc.clock, ctx, core.chat.agent, public_id, limit=limit, offset=offset
        )
        return TraceDetail.model_validate(found)
