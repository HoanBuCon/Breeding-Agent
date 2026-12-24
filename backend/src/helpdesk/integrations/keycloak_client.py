"""HTTP to Keycloak with one of the three service accounts: the token, one time limit for all the
requests of an operation, and what a failed answer means. Nothing Keycloak sends back in a
failure, and nothing that was sent to it, appears in an error."""

import json
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import quote

import httpx

from helpdesk.core.config import Settings
from helpdesk.core.directory import (
    CALL_TIMEOUT_SECONDS,
    DirectoryRejectedError,
    TemporaryDirectoryError,
    UnreachableDirectoryError,
)

_MAX_BODY_BYTES = 1_000_000
# A token is replaced this long before it runs out, longer than one operation can take.
_TOKEN_MARGIN_SECONDS = 10.0
_IDENTIFIER = re.compile(r"[A-Za-z0-9-]+")
_UNREACHABLE_STATUSES = (429, 502, 503, 504)

_TOO_SLOW = "Hệ thống tài khoản không trả lời kịp."
_UNREADABLE = "Hệ thống tài khoản trả về dữ liệu không đọc được."
_NO_CONNECTION = "Không kết nối được tới hệ thống tài khoản."
_NO_SIGN_IN = (
    "Tài khoản dịch vụ không đăng nhập được vào hệ thống tài khoản. Kiểm tra KEYCLOAK_BASE_URL, "
    "KEYCLOAK_REALM, mã client và bí mật."
)


@dataclass(frozen=True, slots=True)
class Reply:
    status: int
    body: bytes

    def data(self) -> Any:
        try:
            return json.loads(self.body)
        except ValueError:
            raise TemporaryDirectoryError(_UNREADABLE) from None


def checked_identifier(value: object) -> str:
    """An id Keycloak sent, before it becomes part of a path."""
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise TemporaryDirectoryError(_UNREADABLE)
    return value


def raise_for(reply: Reply, what: str) -> None:
    """``what`` names the call in Vietnamese."""
    status = reply.status
    if 200 <= status < 300:
        return
    message = f"Hệ thống tài khoản trả lời HTTP {status} khi {what}."
    if status in _UNREACHABLE_STATUSES or 300 <= status < 400:
        raise UnreachableDirectoryError(message)
    if status == 401:
        raise UnreachableDirectoryError(_NO_SIGN_IN)
    if status == 408 or status >= 500:
        raise TemporaryDirectoryError(message)
    raise DirectoryRejectedError(message)


class Call:
    """The requests of one operation; together they end within ``CALL_TIMEOUT_SECONDS``."""

    def __init__(self, client: "KeycloakClient") -> None:
        self._client = client
        self._deadline = client.monotonic() + CALL_TIMEOUT_SECONDS

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, str | int] | None = None,
        body: Any = None,
    ) -> Reply:
        """``path`` is below the admin API of the realm. A refused token is replaced once."""
        url = self._client.admin_root + path
        for renew in (False, True):
            token = self._token(renew=renew)
            reply = self._send(
                method,
                url,
                headers={"Authorization": f"Bearer {token}"},
                params=params,
                json=body,
            )
            if reply.status != 401:
                break
        return reply

    def _token(self, *, renew: bool) -> str:
        client = self._client
        kept = client.kept_token
        if kept and not renew and client.monotonic() < kept[1]:
            return kept[0]
        reply = self._send("POST", client.token_url, data=client.credentials)
        if reply.status >= 500 or reply.status == 429:
            raise_for(reply, "đăng nhập")
        try:
            answer = reply.data() if reply.status == 200 else {}
            token = str(answer["access_token"])
            lifetime = float(answer["expires_in"])
        except (KeyError, TypeError, ValueError, TemporaryDirectoryError):
            raise UnreachableDirectoryError(_NO_SIGN_IN) from None
        client.kept_token = token, client.monotonic() + lifetime - _TOKEN_MARGIN_SECONDS
        return token

    def _remaining(self) -> float:
        remaining = self._deadline - self._client.monotonic()
        if remaining <= 0:
            raise TemporaryDirectoryError(_TOO_SLOW)
        return remaining

    def _send(self, method: str, url: str, **kwargs: Any) -> Reply:
        # ``from None``: the exceptions of httpx hold the request, with the password or secret.
        try:
            with self._client.http.stream(
                method, url, timeout=self._remaining(), **kwargs
            ) as response:
                body = bytearray()
                for chunk in response.iter_bytes():
                    body += chunk
                    # An answer that trickles in would pass the per-read limit for ever.
                    self._remaining()
                    if len(body) > _MAX_BODY_BYTES:
                        raise TemporaryDirectoryError(_UNREADABLE)
                return Reply(response.status_code, bytes(body))
        except httpx.ConnectTimeout:
            raise UnreachableDirectoryError(_NO_CONNECTION) from None
        except httpx.TimeoutException:
            raise TemporaryDirectoryError(_TOO_SLOW) from None
        except (httpx.HTTPError, httpx.InvalidURL):
            raise UnreachableDirectoryError(_NO_CONNECTION) from None


ServiceAccount = Literal["recovery", "lifecycle", "readonly"]


class KeycloakClient:
    """One service account. Keeps its access token in memory. Threads may share it."""

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
        monotonic: Callable[[], float] = time.monotonic,
        account: ServiceAccount = "recovery",
    ) -> None:
        base = settings.keycloak_base_url.rstrip("/")
        realm = quote(settings.keycloak_realm, safe="")
        self.token_url = f"{base}/realms/{realm}/protocol/openid-connect/token"
        self.admin_root = f"{base}/admin/realms/{realm}"
        self.credentials = {
            "grant_type": "client_credentials",
            "client_id": getattr(settings, f"keycloak_{account}_client_id"),
            "client_secret": getattr(
                settings, f"keycloak_{account}_client_secret"
            ).get_secret_value(),
        }
        self.kept_token: tuple[str, float] | None = None
        self.monotonic = monotonic
        self.http = httpx.Client(transport=transport)

    def call(self) -> Call:
        return Call(self)

    def close(self) -> None:
        self.http.close()
