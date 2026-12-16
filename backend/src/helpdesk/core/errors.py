"""Errors raised by the application."""


class DomainError(Exception):
    """A business failure with a stable code, safe to report to the caller or the agent.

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
