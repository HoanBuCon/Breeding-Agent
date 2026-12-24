"""The audit log for IT admins (FR-AUD-03, UR-E1): a filtered, paged list and its CSV export.
Every endpoint needs the ``it_admin`` role (SRS 2.2); the service checks it again."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response

from helpdesk.api.deps import Admin, Core, portal_context, transaction
from helpdesk.api.params import CODE_PATTERN, DEFAULT_PAGE_SIZE, MAX_CODE_CHARS, Limit, Offset
from helpdesk.api.schemas.audit import AuditEntryOut, AuditPage
from helpdesk.api.schemas.common import NO_CONTROL_CHARACTERS
from helpdesk.core.clock import VIETNAM_TIME
from helpdesk.models.enums import AuditOutcome, Channel
from helpdesk.services.oversight import audit_csv, audit_log
from helpdesk.services.oversight.audit_log import AuditFilter
from helpdesk.services.paging import SortOrder

router = APIRouter(prefix="/desk/audit", tags=["audit"])

TRUNCATED_HEADER = "X-Export-Truncated"
_ACTION_PATTERN = r"^[a-z0-9_.]+$"


def _filter(
    date_from: Annotated[
        datetime | None, Query(alias="from", description="Entries at or after this time")
    ] = None,
    date_to: Annotated[
        datetime | None, Query(alias="to", description="Entries before this time")
    ] = None,
    actor_type: Annotated[audit_log.ActorType | None, Query()] = None,
    actor: Annotated[
        str | None,
        Query(max_length=MAX_CODE_CHARS, pattern=CODE_PATTERN, description="Employee code"),
    ] = None,
    channel: Channel | None = None,
    action: Annotated[
        str | None,
        Query(
            max_length=MAX_CODE_CHARS,
            pattern=_ACTION_PATTERN,
            description="Start of the action code, such as ``ticket.``",
        ),
    ] = None,
    outcome: AuditOutcome | None = None,
    rule_id: Annotated[str | None, Query(max_length=MAX_CODE_CHARS, pattern=CODE_PATTERN)] = None,
    ticket: Annotated[
        str | None,
        Query(max_length=MAX_CODE_CHARS, pattern=CODE_PATTERN, description="Ticket number"),
    ] = None,
    conversation: Annotated[
        str | None,
        Query(
            max_length=MAX_CODE_CHARS,
            pattern=NO_CONTROL_CHARACTERS,
            description="Public id of the conversation",
        ),
    ] = None,
) -> AuditFilter:
    return AuditFilter(
        date_from=date_from,
        date_to=date_to,
        actor_type=actor_type,
        actor_code=actor,
        channel=channel,
        action_prefix=action,
        outcome=outcome,
        rule_id=rule_id,
        ticket_number=ticket,
        conversation_public_id=conversation,
    )


Filters = Annotated[AuditFilter, Depends(_filter)]
Order = Annotated[SortOrder, Query(description="Direction of the time order")]


@router.get("", operation_id="audit_list", response_model=AuditPage)
def list_entries(
    request: Request,
    core: Core,
    user: Admin,
    flt: Filters,
    order: Order = SortOrder.DESC,
    limit: Limit = DEFAULT_PAGE_SIZE,
    offset: Offset = 0,
):
    """The log, newest first unless ``order`` is ``asc``."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        rows, total = audit_log.list_entries(
            session, ctx, flt, order=order, limit=limit, offset=offset
        )
        return AuditPage(items=[AuditEntryOut.model_validate(row) for row in rows], total=total)


@router.get(
    "/export.csv",
    operation_id="audit_export",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}, "description": "The filtered log as CSV"}},
)
def export_csv(
    request: Request, core: Core, user: Admin, flt: Filters, order: Order = SortOrder.DESC
):
    """The same filtered set without paging, at most ``MAX_EXPORT_ROWS`` rows; when more match,
    the response carries ``X-Export-Truncated: 1``."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        rows, truncated = audit_log.export_entries(session, core.rc.clock, ctx, flt, order=order)
        stamp = core.rc.clock.now().astimezone(VIETNAM_TIME).strftime("%Y%m%d-%H%M%S")
        headers = {"Content-Disposition": f'attachment; filename="audit-log-{stamp}.csv"'}
        if truncated:
            headers[TRUNCATED_HEADER] = "1"
        return Response(
            content=audit_csv.render(rows), media_type="text/csv; charset=utf-8", headers=headers
        )
