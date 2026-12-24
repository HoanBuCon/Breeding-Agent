"""What the web portal asks of an external account system that also signs people in (FR-IDP-08,
FR-IDP-09). An adapter in ``helpdesk.integrations`` implements ``SignInProvider``.

Calls end within ``CALL_TIMEOUT_SECONDS`` each and raise ``DirectoryError``; error messages hold
no code and no token.
"""

from dataclasses import dataclass, field
from typing import Protocol

from helpdesk.core.directory import DirectoryAccount, DirectoryRejectedError


class SignInEndedError(DirectoryRejectedError):
    """The external system no longer keeps this sign-in alive."""

    code_name = "sign_in_ended"


@dataclass(frozen=True)
class SignInTokens:
    """``subject`` is the permanent id of the account over there."""

    subject: str
    refresh_token: str = field(repr=False)


@dataclass(frozen=True)
class ExternalIdentity:
    account: DirectoryAccount
    username: str
    employee_codes: tuple[str, ...]
    # When the password was set; None when the account has none of its own
    password_set_at: int | None


class SignInProvider(Protocol):
    def authorization_url(
        self, *, redirect_uri: str, state: str, nonce: str, code_challenge: str
    ) -> str:
        """Where the browser goes to sign in. The password is asked for every time."""
        ...

    def redeem(
        self, *, code: str, code_verifier: str, redirect_uri: str, nonce: str
    ) -> SignInTokens:
        """Exchange the code and check the identity token. Raises ``DirectoryRejectedError``
        for a code or a token that does not hold."""
        ...

    def renew(self, refresh_token: str) -> str:
        """The refresh token to use next. Raises ``SignInEndedError``."""
        ...

    def end(self, refresh_token: str) -> None:
        """End the sign-in over there, for every application."""
        ...

    def identity(self, subject: str) -> ExternalIdentity: ...

    def holders_of_code(self, employee_code: str) -> frozenset[str]:
        """Subjects of every account that carries this employee code."""
        ...

    def close(self) -> None: ...
