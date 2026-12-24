"""Errors that cross the boundary."""

from helpdesk.core.errors import DomainError


class ServiceUnavailableError(DomainError):
    """The other service does not answer. The code tells the browser what is paused."""


class TurnRejectedError(DomainError):
    """The turn token is forged, expired, or its turn is over."""
