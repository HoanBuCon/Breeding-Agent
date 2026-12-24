"""The serving side of the internal API: the service key, errors that say nothing about what was
sent, and the schemas that FastAPI does not list by itself."""

import hmac
import logging
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import TypeAdapter
from pydantic.json_schema import JsonSchemaMode
from starlette.types import ASGIApp, Receive, Scope, Send

from helpdesk.contract.errors import ServiceUnavailableError, TurnRejectedError
from helpdesk.core.errors import DomainError
from helpdesk.core.logging import error_facts
from helpdesk.wire import protocol

logger = logging.getLogger(__name__)

_REF_TEMPLATE = "#/components/schemas/{model}"


class ServiceKeyMiddleware:
    """Refuses every request without the service key, before its body is read. ``open_paths``
    answer anybody (the health check)."""

    def __init__(
        self, app: ASGIApp, key: Callable[[], str], open_paths: Sequence[str] = ()
    ) -> None:
        self._app = app
        self._key = key
        self._open_paths = frozenset(open_paths)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan" or scope.get("path") in self._open_paths:
            await self._app(scope, receive, send)
            return
        if scope["type"] != "http" or not self._holds_the_key(scope):
            await JSONResponse({"detail": protocol.UNAUTHORIZED}, 401)(scope, receive, send)
            return
        await self._app(scope, receive, send)

    def _holds_the_key(self, scope: Scope) -> bool:
        expected = self._key().encode()
        wanted = protocol.KEY_HEADER.lower().encode()
        shown = next((value for name, value in scope["headers"] if name == wanted), b"")
        return bool(expected) and hmac.compare_digest(shown, expected)


def hide_request_bodies(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, __: RequestValidationError) -> JSONResponse:
        # The default answer repeats the rejected body.
        return JSONResponse({"detail": "invalid_request"}, 422)


@contextmanager
def guarded() -> Iterator[None]:
    """Turn what an endpoint raises into a status and a code. Left to the server, an unexpected
    error would be logged with its message, which may quote the conversation."""
    try:
        yield
    except HTTPException:
        raise
    except TurnRejectedError:
        raise HTTPException(403, protocol.TURN_REJECTED) from None
    except ServiceUnavailableError:
        raise HTTPException(503, "service_unavailable") from None
    except DomainError as error:
        logger.warning("internal call refused", extra={"code": error.code})
        raise HTTPException(409, error.code) from None
    except Exception as error:
        logger.error("internal call failed", extra=error_facts(error))
        raise HTTPException(500, "internal_error") from None


def add_frames(app: FastAPI, path: str, models: Sequence[type]) -> None:
    """Describe the lines of the streamed answer at ``path`` in the OpenAPI document; FastAPI
    lists only what an endpoint declares as its response model."""
    original = app.openapi

    def openapi() -> dict[str, Any]:
        document = original()
        inputs: list[tuple[type, JsonSchemaMode, TypeAdapter[Any]]] = [
            (model, "serialization", TypeAdapter(model)) for model in models
        ]
        _, definitions = TypeAdapter.json_schemas(inputs, ref_template=_REF_TEMPLATE)
        components = document.setdefault("components", {}).setdefault("schemas", {})
        components.update(definitions.get("$defs", {}))
        refs = [{"$ref": _REF_TEMPLATE.format(model=model.__name__)} for model in models]
        content = {protocol.NDJSON: {"schema": {"oneOf": refs}}}
        for route, operations in document["paths"].items():
            if route.startswith(path) and "200" in operations["post"]["responses"]:
                operations["post"]["responses"]["200"]["content"] = content
        return document

    app.openapi = openapi
