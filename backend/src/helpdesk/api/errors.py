"""One error shape for every failure: ``{"error": {"code": ..., "message": ...}}``.

A 500 never carries the exception: the details go to the log only.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from helpdesk.api.schemas.common import ErrorBody, ErrorResponse
from helpdesk.api.security import REQUEST_ID_HEADER, route_label
from helpdesk.contract.errors import ServiceUnavailableError
from helpdesk.core.directory import TemporaryDirectoryError
from helpdesk.core.errors import (
    DomainError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
    RateLimitedError,
    UnauthenticatedError,
)
from helpdesk.policy.decision import Decision

logger = logging.getLogger(__name__)

INTERNAL_MESSAGE = "Hệ thống gặp sự cố. Vui lòng thử lại sau."
VALIDATION_MESSAGE = "Dữ liệu gửi lên không hợp lệ."
ASSISTANT_UNAVAILABLE_MESSAGE = (
    "Trợ lý đang tạm ngừng. Các phần khác của cổng vẫn dùng được, bạn thử lại sau nhé."
)

# First match wins; anything else is a conflict with the current state.
_STATUS_BY_CLASS: tuple[tuple[type[DomainError], int], ...] = (
    (NotFoundError, 404),
    (ForbiddenError, 403),
    (UnauthenticatedError, 401),
    (RateLimitedError, 429),
    (InvalidInputError, 422),
    (TemporaryDirectoryError, 503),
)
# A denial that says the thing does not exist for this caller must look like any other 404.
_HIDDEN_DENIALS = frozenset({"approval_not_found", "actor_not_approver"})
_CONFLICT_DENIALS = frozenset({"approval_not_pending"})


def status_of(error: DomainError) -> int:
    return next((status for kind, status in _STATUS_BY_CLASS if isinstance(error, kind)), 409)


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

    @app.exception_handler(ServiceUnavailableError)
    async def _assistant_down(_: Request, __: ServiceUnavailableError) -> JSONResponse:
        # The only other service the portal asks is Agent 67.
        return error_response(503, "assistant_unavailable", ASSISTANT_UNAVAILABLE_MESSAGE)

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
