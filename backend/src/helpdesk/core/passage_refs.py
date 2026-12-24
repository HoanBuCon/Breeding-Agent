"""The shape of a passage reference such as ``KB-001#2``."""

MAX_ORD_DIGITS = 9  # a longer number cannot name a passage, and must not reach the database


def split_ref(ref: str) -> tuple[str, int] | None:
    """``("KB-001", 2)`` for ``KB-001#2``; None when it does not have that shape."""
    code, separator, number = ref.rpartition("#")
    if not separator or not code or not number.isascii() or not number.isdigit():
        return None
    if len(number) > MAX_ORD_DIGITS:
        return None
    return code, int(number)
