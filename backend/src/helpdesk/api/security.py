"""Cookies and the CSRF check of the web layer (ARCHITECTURE section 6, NFR-SEC-03).

Three cookies, all HttpOnly and SameSite=Lax:
- ``hd_session``: signed employee id and password stamp of a logged-in person;
- ``hd_conversations``: signed map of public id to access token for the anonymous conversations
  of this browser (the database keeps only the hash of each token);
- ``hd_client``: random id of the browser, one half of the request source of BR-02.
"""

import logging
import time
import uuid
from dataclasses import dataclass

from fastapi import HTTPException, Request, Response
from itsdangerous import BadData, URLSafeSerializer, URLSafeTimedSerializer
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from helpdesk.core.logging import request_id_var

logger = logging.getLogger(__name__)

SESSION_COOKIE = "hd_session"
CONVERSATIONS_COOKIE = "hd_conversations"
CLIENT_COOKIE = "hd_client"
CLIENT_COOKIE_MAX_AGE = 365 * 24 * 3600
CONVERSATIONS_COOKIE_MAX_AGE = 7 * 24 * 3600
MAX_COOKIE_CONVERSATIONS = 5  # a browser cookie jar is small; older ones are dropped

# A custom header cannot be sent by a plain cross-site form, and a cross-site script needs a
# CORS preflight that only the configured origins pass.
CSRF_HEADER = "X-Requested-With"
CSRF_VALUE = "helpdesk-web"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

_SESSION_SALT = "helpdesk/session/v1"
_CONVERSATIONS_SALT = "helpdesk/conversation-cookie/v1"
_CLIENT_SALT = "helpdesk/client-cookie/v1"


def set_http_only_cookie(
    response: Response, name: str, value: str, *, max_age: int, secure: bool
) -> None:
    """The one way this application sets a cookie: never readable by a script."""
    response.set_cookie(
        name, value, max_age=max_age, httponly=True, samesite="lax", secure=secure, path="/"
    )


@dataclass(frozen=True, slots=True)
class SessionClaims:
    employee_id: int
    password_stamp: int


class SessionCodec:
    def __init__(self, secret: str, max_age_seconds: int) -> None:
        self._signer = URLSafeTimedSerializer(secret, salt=_SESSION_SALT)
        self._max_age = max_age_seconds

    def encode(self, claims: SessionClaims) -> str:
        return self._signer.dumps({"e": claims.employee_id, "p": claims.password_stamp})

    def decode(self, value: str | None) -> SessionClaims | None:
        """None for a missing, forged or expired cookie."""
        if not value:
            return None
        try:
            data = self._signer.loads(value, max_age=self._max_age)
            return SessionClaims(int(data["e"]), int(data["p"]))
        except (BadData, KeyError, TypeError, ValueError):
            return None


class ConversationCookie:
    """The anonymous conversations a browser may open, as (public id, access token)."""

    def __init__(self, secret: str) -> None:
        self._signer = URLSafeSerializer(secret, salt=_CONVERSATIONS_SALT)

    def decode(self, value: str | None) -> dict[str, str]:
        if not value:
            return {}
        try:
            data = self._signer.loads(value)
        except BadData:
            return {}
        if not isinstance(data, dict):
            return {}
        return {str(key): str(token) for key, token in data.items()}

    def add(self, value: str | None, public_id: str, token: str) -> str:
        known = self.decode(value)
        known.pop(public_id, None)
        kept = list(known.items())[-(MAX_COOKIE_CONVERSATIONS - 1) :]
        return self._signer.dumps(dict([*kept, (public_id, token)]))


class ClientCookie:
    """The browser id of BR-02, issued and signed by the server. An id the server did not issue
    (missing, altered, made up to dodge a limit) reads as no id, and the caller issues a new one."""

    def __init__(self, secret: str) -> None:
        self._signer = URLSafeSerializer(secret, salt=_CLIENT_SALT)

    def issue(self, client_id: str) -> str:
        return self._signer.dumps(client_id)

    def read(self, value: str | None) -> str | None:
        if not value:
            return None
        try:
            client_id = self._signer.loads(value)
        except BadData:
            return None
        return client_id if isinstance(client_id, str) else None


def verify_csrf(request: Request) -> None:
    """Refuse a state-changing request without the custom header, or from a foreign origin.

    Applied to the whole app, so a new route cannot forget it. ``Origin`` is checked when the
    browser sends it: same host, or one of the configured origins.
    """
    if request.method in SAFE_METHODS:
        return
    if request.headers.get(CSRF_HEADER) != CSRF_VALUE:
        raise HTTPException(status_code=403, detail="csrf_header_missing")
    origin = request.headers.get("origin")
    if origin is None:
        return
    allowed = request.app.state.core.api.cors_origins
    same_host = origin.split("://", 1)[-1] == request.headers.get("host")
    if origin not in allowed and not same_host:
        raise HTTPException(status_code=403, detail="csrf_origin_refused")


REQUEST_ID_HEADER = "X-Request-ID"


def route_label(scope: Scope) -> str:
    """The route template (``/phone/{token}``), never the real path, which may hold a token."""
    return getattr(scope.get("route"), "path", "unmatched")


class RequestIdMiddleware:
    """Gives every request its own random id, readable as ``request.state.request_id`` and sent
    back in ``X-Request-ID`` so a log line or an audit trail can be tied to one request. Logs one
    line when the request ends; for an event stream that is when the browser leaves.

    Plain ASGI rather than ``BaseHTTPMiddleware`` so event streams are not buffered. The id is
    not a business value, so it does not go through ``Rng``.
    """

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        request_id = uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        # Not reset afterwards: the handler of unexpected errors runs outside this middleware and
        # logs with the same id. Each request is its own task, so the value stays with it.
        request_id_var.set(request_id)
        started = time.perf_counter()
        status: int | None = None

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message.setdefault("headers", []).append(
                    (REQUEST_ID_HEADER.lower().encode(), request_id.encode())
                )
            await send(message)

        try:
            await self._app(scope, receive, send_with_id)
        finally:
            logger.info(
                "request",
                extra={
                    "method": scope["method"],
                    "route": route_label(scope),
                    "status": status or 500,  # nothing sent: the error handler answers 500
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                },
            )
