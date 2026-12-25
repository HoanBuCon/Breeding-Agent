"""The search box of the portal."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from helpdesk.api.deps import Core, LoggedIn, portal_context, transaction
from helpdesk.api.params import MAX_SEARCH_CHARS
from helpdesk.api.schemas.common import NO_CONTROL_CHARACTERS
from helpdesk.api.schemas.search import SearchOut
from helpdesk.services import search

router = APIRouter(prefix="/search", tags=["search"])


@router.get("", operation_id="search", response_model=SearchOut)
def search_everything(
    request: Request,
    core: Core,
    user: LoggedIn,
    q: Annotated[
        str,
        Query(min_length=2, max_length=MAX_SEARCH_CHARS, pattern=NO_CONTROL_CHARACTERS),
    ],
):
    """What the caller may open that holds every word of ``q``; case and Vietnamese marks are
    ignored, and ``q`` is never a pattern."""
    with transaction(core) as session:
        ctx = portal_context(session, core, request, user)
        return SearchOut.model_validate(search.search(session, ctx, q))
