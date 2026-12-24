"""Sessions of the web portal when an external system signs people in (FR-IDP-08, FR-IDP-09).

The browser only holds a random id; the refresh token stays in this process and is never written
down, so a restart signs everybody out. Like ``EventHub`` this assumes one API process.

A session is checked again against the external system after ``RECHECK_AFTER``, and is not used
past ``VERIFY_LIMIT`` without a successful check: a disabled account, ended sessions or a changed
password take effect within that time.
"""

import base64
import hashlib
import logging
import secrets
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from helpdesk.core.clock import Clock
from helpdesk.core.directory import DirectoryError, DirectoryRejectedError
from helpdesk.core.rng import Rng
from helpdesk.core.sign_in import SignInProvider

CALLBACK_PATH = "/api/auth/oidc/callback"
RECHECK_AFTER = timedelta(minutes=4)
VERIFY_LIMIT = timedelta(minutes=5)  # FR-IDP-09
LOGIN_LIFETIME = timedelta(minutes=10)
# Anybody can start a sign-in, so how many are remembered is bounded.
MAX_STARTED_LOGINS = 1000
_TOKEN_ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"  # noqa: S105 - an alphabet
_TOKEN_LENGTH = 48  # also a valid PKCE code_verifier (43 to 128 characters)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class StartedLogin:
    browser_token: str
    nonce: str
    code_verifier: str = field(repr=False)
    return_to: str
    expires_at: datetime


@dataclass
class PortalSession:
    employee_id: int
    employee_code: str
    password_stamp: int
    subject: str
    refresh_token: str = field(repr=False)
    password_set_at: int | None
    checked_at: datetime
    expires_at: datetime
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False)


def safe_return_path(value: str | None) -> str:
    """A path inside the application, else the home page: never an address of another site.
    Browsers drop tabs and read a backslash as a slash, hence the character checks."""
    if (
        not value
        or not value.startswith("/")
        or value.startswith("//")
        or "\\" in value
        or not all(" " < char <= "~" for char in value)
    ):
        return "/"
    return value


class ExternalSessions:
    def __init__(
        self,
        provider: SignInProvider,
        clock: Clock,
        rng: Rng,
        *,
        public_url: str,
        max_age_seconds: int,
    ) -> None:
        self.provider = provider
        self.redirect_uri = public_url.rstrip("/") + CALLBACK_PATH
        self._clock = clock
        self._rng = rng
        self._max_age = timedelta(seconds=max_age_seconds)
        self._guard = threading.Lock()
        self._started: dict[str, StartedLogin] = {}
        self._sessions: dict[str, PortalSession] = {}

    def begin(self, return_to: str | None) -> tuple[str, str]:
        """Where to send the browser, and the token its cookie must bring back."""
        now = self._clock.now()
        state, nonce, verifier, browser_token = (self._token() for _ in range(4))
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        url = self.provider.authorization_url(
            redirect_uri=self.redirect_uri,
            state=state,
            nonce=nonce,
            code_challenge=challenge.rstrip(b"=").decode(),
        )
        with self._guard:
            self._started = {k: v for k, v in self._started.items() if v.expires_at > now}
            while len(self._started) >= MAX_STARTED_LOGINS:
                del self._started[next(iter(self._started))]
            self._started[state] = StartedLogin(
                browser_token,
                nonce,
                verifier,
                safe_return_path(return_to),
                now + LOGIN_LIFETIME,
            )
        return url, browser_token

    def take(self, state: str, browser_token: str) -> StartedLogin | None:
        """The sign-in this answer belongs to, once; None for a ``state`` that is unknown, used,
        expired or was started by another browser."""
        with self._guard:
            started = self._started.get(state)
            if started is None or not secrets.compare_digest(
                started.browser_token.encode(), browser_token.encode()
            ):
                return None
            del self._started[state]
        return started if started.expires_at > self._clock.now() else None

    def open(
        self,
        *,
        employee_id: int,
        employee_code: str,
        password_stamp: int,
        subject: str,
        refresh_token: str,
        password_set_at: int | None,
        checked_at: datetime,
    ) -> str:
        session_id = self._token()
        session = PortalSession(
            employee_id,
            employee_code,
            password_stamp,
            subject,
            refresh_token,
            password_set_at,
            checked_at,
            self._clock.now() + self._max_age,
        )
        with self._guard:
            now = self._clock.now()
            self._sessions = {k: v for k, v in self._sessions.items() if v.expires_at > now}
            self._sessions[session_id] = session
        return session_id

    def current(self, session_id: str) -> PortalSession | None:
        """The session, after checking it again when that is due."""
        session = self._sessions.get(session_id)
        if session is None:
            return None
        with session.lock:
            if session_id not in self._sessions:
                return None
            now = self._clock.now()
            if now >= session.expires_at:
                self.close(session_id)
                return None
            if now - session.checked_at < RECHECK_AFTER:
                return session
            try:
                self._check_again(session)
            except DirectoryRejectedError as error:
                logger.info("portal session ended", extra={"reason": error.code})
                self.close(session_id)
                return None
            except DirectoryError as error:
                logger.warning("portal session not verified", extra={"reason": error.code})
                if now - session.checked_at < VERIFY_LIMIT:
                    return session
                self.forget(session_id)
                return None
            session.checked_at = now
            return session

    def close(self, session_id: str) -> None:
        """Forget the session and end the sign-in over there, which also ends the single
        sign-on of this browser. A system that cannot be reached does not keep the session."""
        session = self.forget(session_id)
        if session is not None:
            self.end_sign_in(session.refresh_token)

    def end_sign_in(self, refresh_token: str) -> None:
        try:
            self.provider.end(refresh_token)
        except DirectoryError as error:
            logger.warning("sign-in not ended over there", extra={"reason": error.code})

    def forget(self, session_id: str) -> PortalSession | None:
        """Drop the session here only; the sign-in over there goes on."""
        with self._guard:
            return self._sessions.pop(session_id, None)

    def _check_again(self, session: PortalSession) -> None:
        """Raises ``DirectoryRejectedError`` when the session must end. Renewing notices a
        disabled account and ended sessions, but not a new password."""
        session.refresh_token = self.provider.renew(session.refresh_token)
        identity = self.provider.identity(session.subject)
        if (
            not identity.account.enabled
            or identity.password_set_at != session.password_set_at
            or identity.employee_codes != (session.employee_code,)
        ):
            raise DirectoryRejectedError("Tài khoản đã thay đổi ở hệ thống tài khoản.")

    def _token(self) -> str:
        return self._rng.token(_TOKEN_LENGTH, _TOKEN_ALPHABET)
