"""Diacritic-insensitive lookup in the small tables the agent searches (resources, catalogue)."""

import difflib

from helpdesk.services.knowledge.normalize import normalize, tokenize

FUZZY_CUTOFF = 0.75


def _fuzzy_hit(tokens: list[str], haystack: str) -> bool:
    words = tokenize(haystack)
    return all(
        difflib.get_close_matches(token, words, n=1, cutoff=FUZZY_CUTOFF) for token in tokens
    )


def matching_rows[Row](query: str, rows: list[tuple[Row, str]]) -> list[Row]:
    """Rows whose text contains every word of ``query``; when none does, rows whose words are
    close to the typed ones. The tables are small by design, so the matching is done here, not
    in SQL. ``rows`` pairs each row with the text to search in."""
    tokens = tokenize(query)
    haystacks = [(row, normalize(text)) for row, text in rows]
    hits = [row for row, text in haystacks if all(token in text for token in tokens)]
    if hits:
        return hits
    return [row for row, text in haystacks if _fuzzy_hit(tokens, text)]
