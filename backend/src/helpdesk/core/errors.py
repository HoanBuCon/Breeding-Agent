"""Errors raised by the application.

The class says what kind of failure it is and so which HTTP status the API answers
(``api/errors.status_of``); the code only names it.
"""


class DomainError(Exception):
    """A business failure with a stable code, safe to report to the caller or the agent. This class
    itself is for a request that is fine but does not fit the state of things.

    Policy denials are NOT errors: services return them as ``ServiceResult`` so that the
    audit row of the denial is committed (see ``services/result.py``).
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class NotFoundError(DomainError):
    pass


class ForbiddenError(DomainError):
    """The caller's role does not allow a read. Writes are refused by the policy engine."""


class InvalidInputError(DomainError):
    """The request itself is wrong, whatever the state: a missing, too long or unknown value."""


class RateLimitedError(DomainError):
    """Too many requests in a period; the same request may work later."""


class UnauthenticatedError(DomainError):
    """The session behind the request no longer stands for anybody."""


class MissingSettingsError(DomainError):
    """A process was asked for something it has no configuration for. Names variables only."""

    def __init__(self, variables: list[str]) -> None:
        super().__init__("missing_setting", "Thiếu biến cấu hình: " + ", ".join(variables))
