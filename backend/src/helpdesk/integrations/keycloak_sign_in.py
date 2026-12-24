"""Sign-in to the web portal through Keycloak: Authorization Code with PKCE (FR-IDP-08), tried
with Keycloak 26.8.4. The portal has its own confidential client; who the signed-in account is
gets read with the read-only service account. Keycloak echoes ``state`` and ``nonce`` whatever
they are, so both are compared here.

Nothing sent to or received from Keycloak appears in an error.
"""

import secrets
from typing import Any
from urllib.parse import quote, urlencode

import httpx
import jwt

from helpdesk.core.clock import Clock
from helpdesk.core.config import Settings
from helpdesk.core.directory import (
    CALL_TIMEOUT_SECONDS,
    DirectoryRejectedError,
    TemporaryDirectoryError,
    UnreachableDirectoryError,
)
from helpdesk.core.sign_in import ExternalIdentity, SignInEndedError, SignInTokens
from helpdesk.integrations.keycloak import KeycloakReader
from helpdesk.integrations.keycloak_client import KeycloakClient

_ALGORITHM = "RS256"
_CLOCK_LEEWAY_SECONDS = 30
_NOT_ANSWERING = "Hệ thống tài khoản không trả lời được yêu cầu đăng nhập."
_CODE_REFUSED = "Hệ thống tài khoản không chấp nhận lần đăng nhập này."
_BAD_TOKEN = "Mã định danh của hệ thống tài khoản không hợp lệ."  # noqa: S105 - a message
_ENDED = "Phiên đăng nhập ở hệ thống tài khoản đã kết thúc."


class KeycloakSignIn:
    def __init__(
        self,
        settings: Settings,
        clock: Clock,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        base = settings.keycloak_base_url.rstrip("/")
        self._issuer = f"{base}/realms/{quote(settings.keycloak_realm, safe='')}"
        self._endpoint = f"{self._issuer}/protocol/openid-connect"
        self._client_id = settings.keycloak_portal_client_id
        self._client_secret = settings.keycloak_portal_client_secret
        self._clock = clock
        self._http = httpx.Client(transport=transport, timeout=CALL_TIMEOUT_SECONDS)
        self._reader = KeycloakReader(
            KeycloakClient(settings, transport=transport, account="readonly")
        )
        self._keys: dict[str, jwt.PyJWK] = {}

    def close(self) -> None:
        self._http.close()
        self._reader.close()

    def authorization_url(
        self, *, redirect_uri: str, state: str, nonce: str, code_challenge: str
    ) -> str:
        query = {
            "response_type": "code",
            "client_id": self._client_id,
            "redirect_uri": redirect_uri,
            "scope": "openid",
            "state": state,
            "nonce": nonce,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            # Without it Keycloak signs the browser in again silently, after a password change too.
            "prompt": "login",
        }
        return f"{self._endpoint}/auth?{urlencode(query)}"

    def redeem(
        self, *, code: str, code_verifier: str, redirect_uri: str, nonce: str
    ) -> SignInTokens:
        answer = self._token_request(
            {
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": code_verifier,
                "redirect_uri": redirect_uri,
            },
            refused=DirectoryRejectedError(_CODE_REFUSED),
        )
        claims = self._verified(str(answer.get("id_token", "")), nonce)
        return SignInTokens(claims["sub"], _refresh_token(answer))

    def renew(self, refresh_token: str) -> str:
        answer = self._token_request(
            {"grant_type": "refresh_token", "refresh_token": refresh_token},
            refused=SignInEndedError(_ENDED),
        )
        return _refresh_token(answer)

    def end(self, refresh_token: str) -> None:
        response = self._post("logout", {"refresh_token": refresh_token})
        # 400: the sign-in was over already.
        if response.status_code not in (200, 204, 400):
            raise TemporaryDirectoryError(_NOT_ANSWERING)

    def identity(self, subject: str) -> ExternalIdentity:
        return self._reader.identity(subject)

    def holders_of_code(self, employee_code: str) -> frozenset[str]:
        return self._reader.holders_of_code(employee_code)

    def _post(self, path: str, form: dict[str, str]) -> httpx.Response:
        credentials = {
            "client_id": self._client_id,
            "client_secret": self._client_secret.get_secret_value(),
        }
        # ``from None``: the exceptions of httpx hold the request, with the code or token.
        try:
            return self._http.post(f"{self._endpoint}/{path}", data=form | credentials)
        except (httpx.HTTPError, httpx.InvalidURL):
            raise UnreachableDirectoryError(_NOT_ANSWERING) from None

    def _token_request(
        self, form: dict[str, str], *, refused: DirectoryRejectedError
    ) -> dict[str, Any]:
        response = self._post("token", form)
        if response.status_code == 400:
            raise refused
        # Anything else, a wrong client secret included, says nothing about the person.
        if response.status_code != 200:
            raise TemporaryDirectoryError(_NOT_ANSWERING)
        try:
            answer = response.json()
        except ValueError:
            raise TemporaryDirectoryError(_NOT_ANSWERING) from None
        if not isinstance(answer, dict):
            raise TemporaryDirectoryError(_NOT_ANSWERING)
        return answer

    def _key(self, key_id: str) -> jwt.PyJWK:
        """Read the published keys again when the id is new: Keycloak rotates them."""
        if key_id not in self._keys:
            try:
                published = self._http.get(f"{self._endpoint}/certs").raise_for_status().json()
                self._keys = {
                    row["kid"]: jwt.PyJWK(row)
                    for row in published["keys"]
                    if row.get("alg") == _ALGORITHM
                }
            except (httpx.HTTPError, ValueError, KeyError, TypeError, jwt.PyJWTError):
                raise TemporaryDirectoryError(_NOT_ANSWERING) from None
        if key_id not in self._keys:
            raise DirectoryRejectedError(_BAD_TOKEN)
        return self._keys[key_id]

    def _verified(self, id_token: str, nonce: str) -> dict[str, Any]:
        try:
            key = self._key(str(jwt.get_unverified_header(id_token).get("kid", "")))
            claims = jwt.decode(
                id_token,
                key,
                algorithms=[_ALGORITHM],
                audience=self._client_id,
                issuer=self._issuer,
                # The times are checked below against the clock of the application.
                options={"require": ["iss", "aud", "exp", "sub"], "verify_exp": False},
            )
        except jwt.PyJWTError:
            raise DirectoryRejectedError(_BAD_TOKEN) from None
        audiences = claims["aud"] if isinstance(claims["aud"], list) else [claims["aud"]]
        authorised = claims.get("azp", self._client_id if len(audiences) == 1 else None)
        expires = claims["exp"]
        if (
            authorised != self._client_id
            or not isinstance(expires, int)
            or expires + _CLOCK_LEEWAY_SECONDS <= self._clock.now().timestamp()
            or not secrets.compare_digest(str(claims.get("nonce", "")).encode(), nonce.encode())
        ):
            raise DirectoryRejectedError(_BAD_TOKEN)
        return claims


def _refresh_token(answer: dict[str, Any]) -> str:
    token = answer.get("refresh_token")
    if not isinstance(token, str) or not token:
        raise TemporaryDirectoryError(_NOT_ANSWERING)
    return token
