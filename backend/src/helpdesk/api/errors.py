"""One error shape for every failure: ``{"error": {"code": ..., "message": ...}}``.

A 500 never carries the exception: the details go to the log only.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from helpdesk.api.schemas import ErrorBody, ErrorResponse
from helpdesk.api.security import REQUEST_ID_HEADER, route_label
from helpdesk.core.errors import DomainError, ForbiddenError, NotFoundError
from helpdesk.policy.decision import Decision

logger = logging.getLogger(__name__)

INTERNAL_MESSAGE = "Hệ thống gặp sự cố. Vui lòng thử lại sau."
VALIDATION_MESSAGE = "Dữ liệu gửi lên không hợp lệ."

_UNAUTHENTICATED_CODES = frozenset({"not_authenticated"})
_RATE_LIMIT_CODES = frozenset(
    {"conversation_rate_limited", "turn_limit_reached", "ticket_rate_limited"}
)
_INVALID_PREFIXES = ("invalid_", "weak_")
# Named like input errors but about the state of the thing, so the request itself was fine.
_STATE_CONFLICT_CODES = frozenset({"invalid_ticket_transition", "invalid_ticket_status"})
# A denial that says the thing does not exist for this caller must look like any other 404.
_HIDDEN_DENIALS = frozenset({"approval_not_found", "actor_not_approver"})
_CONFLICT_DENIALS = frozenset({"approval_not_pending"})


def status_of(error: DomainError) -> int:
    if isinstance(error, NotFoundError):
        return 404
    if isinstance(error, ForbiddenError):
        return 403
    if error.code in _UNAUTHENTICATED_CODES:
        return 401
    if error.code in _RATE_LIMIT_CODES:
        return 429
    if error.code.startswith(_INVALID_PREFIXES) and error.code not in _STATE_CONFLICT_CODES:
        return 422
    return 409


def error_response(status: int, code: str, message: str) -> JSONResponse:
    body = ErrorResponse(error=ErrorBody(code=code, message=message))
    return JSONResponse(status_code=status, content=body.model_dump())


def denial_response(decision: Decision) -> JSONResponse:
    """A policy refusal returned by a service, as the HTTP answer to the person who asked."""
    if decision.reason in _HIDDEN_DENIALS:
        status = 404
    elif decision.reason in _CONFLICT_DENIALS:
        status = 409
    else:
        status = 403
    return error_response(status, decision.reason or "denied", decision.user_hint or "Bị từ chối.")


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _domain(_: Request, error: DomainError) -> JSONResponse:
        return error_response(status_of(error), error.code, error.message)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, error: StarletteHTTPException) -> JSONResponse:
        return error_response(error.status_code, str(error.detail), str(error.detail))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, error: RequestValidationError) -> JSONResponse:
        # The default body repeats the rejected input, which may be a password or an OTP.
        fields = [".".join(str(part) for part in item["loc"]) for item in error.errors()]
        return error_response(422, "invalid_request", f"{VALIDATION_MESSAGE} ({', '.join(fields)})")

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, error: Exception) -> JSONResponse:
        logger.error(
            "unhandled %s on %s %s",
            type(error).__name__,
            request.method,
            route_label(request.scope),
            exc_info=error,
        )
        response = error_response(500, "internal_error", INTERNAL_MESSAGE)
        # This answer does not pass through ``RequestIdMiddleware``.
        response.headers[REQUEST_ID_HEADER] = request.state.request_id
        return response
