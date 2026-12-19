"""Limits and sort direction shared by every paged list of the portal."""

from enum import StrEnum

MAX_PAGE_SIZE = 100
MAX_PAGE_OFFSET = 10**6  # far past any real list; keeps OFFSET inside what the database accepts


class SortOrder(StrEnum):
    ASC = "asc"
    DESC = "desc"
