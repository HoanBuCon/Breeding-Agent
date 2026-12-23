"""Query and path parameters that several routers take. Descriptions are part of the OpenAPI
document, so a parameter with its own wording is declared where it is used."""

from typing import Annotated

from fastapi import Path, Query

from helpdesk.api.schemas.common import NO_CONTROL_CHARACTERS
from helpdesk.services.paging import MAX_PAGE_OFFSET, MAX_PAGE_SIZE

DEFAULT_PAGE_SIZE = 50
MAX_SEARCH_CHARS = 100
MAX_CODE_CHARS = 64
CODE_PATTERN = r"^[A-Za-z0-9._-]+$"

Limit = Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)]
Offset = Annotated[int, Query(ge=0, le=MAX_PAGE_OFFSET)]
PersonSearch = Annotated[
    str | None,
    Query(
        max_length=MAX_SEARCH_CHARS,
        pattern=NO_CONTROL_CHARACTERS,
        description="Part of the employee code or the name",
    ),
]
EmployeeCodePath = Annotated[str, Path(max_length=20, pattern=NO_CONTROL_CHARACTERS)]
