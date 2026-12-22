"""The conversation trace for IT admins (FR-AUD-03 P2, UR-E2): a filtered, paged list of
conversations and the timeline of one. Every endpoint needs the ``it_admin`` role; the service
checks it again."""

from typing import Annotated

from fastapi import APIRouter, Path, Query, Request

from helpdesk.api.deps import Admin, Core, portal_context, transaction
from helpdesk.api.schemas import NO_CONTROL_CHARACTERS
from helpdesk.api.schemas_trace import TraceDetail, TraceList
from helpdesk.services import trace_viewer
from helpdesk.services.paging import MAX_PAGE_OFFSET, MAX_PAGE_SIZE
from helpdesk.services.trace_viewer import TraceFilter

router = APIRouter(prefix="/desk/trace", tags=["trace"])

MAX_CODE_CHARS = 64
_CODE_PATTERN = r"^[A-Za-z0-9._-]+$"

Code = Annotated[str | None, Query(max_length=MAX_CODE_CHARS, pattern=_CODE_PATTERN)]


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
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
):
    """Conversations, newest first."""
    flt = TraceFilter(ticket, employee, conversation, blocked)
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        rows, total = trace_viewer.list_conversations(session, ctx, flt, limit=limit, offset=offset)
        return TraceList.model_validate({"items": rows, "total": total})


@router.get("/{public_id}", operation_id="trace_get", response_model=TraceDetail)
def get_trace(
    request: Request,
    core: Core,
    user: Admin,
    public_id: Annotated[str, Path(max_length=MAX_CODE_CHARS, pattern=NO_CONTROL_CHARACTERS)],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = trace_viewer.DEFAULT_TURNS_PER_PAGE,
    offset: Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)] = 0,
):
    """The timeline of one conversation, a page of turns at a time, oldest first."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        found = trace_viewer.get_trace(session, ctx, public_id, limit=limit, offset=offset)
        return TraceDetail.model_validate(found)
