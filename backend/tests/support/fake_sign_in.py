"""A ``SignInProvider`` in memory: who is at the external system, and what a test changes there."""

from dataclasses import replace

from helpdesk.core.directory import DirectoryAccount, DirectoryError, DirectoryRejectedError
from helpdesk.core.sign_in import ExternalIdentity, SignInEndedError, SignInTokens


def identity_of(*codes: str, username: str | None = None) -> ExternalIdentity:
    """The sign-in name is the one the test rows use (the code in lower case) unless given."""
    return ExternalIdentity(
        username=username if username is not None else "".join(codes[:1]).lower(),
        account=DirectoryAccount(
            enabled=True, locked_out=False, must_change_password=False, groups=frozenset()
        ),
        employee_codes=codes,
        password_set_at=1000,
    )


class FakeSignIn:
    def __init__(self) -> None:
        self.people: dict[str, ExternalIdentity] = {}
        self.signing_in = ""  # the subject the next code stands for
        self.nonce = ""
        self.ended: list[str] = []
        self.sessions_over = False
        self.failure: DirectoryError | None = None

    def add(self, subject: str, *codes: str) -> None:
        self.people[subject] = identity_of(*codes)

    def disable(self, subject: str) -> None:
        person = self.people[subject]
        self.people[subject] = replace(person, account=replace(person.account, enabled=False))

    def change_password(self, subject: str) -> None:
        self.people[subject] = replace(self.people[subject], password_set_at=2000)

    def authorization_url(
        self, *, redirect_uri: str, state: str, nonce: str, code_challenge: str
    ) -> str:
        self.nonce = nonce
        return f"http://id.test/auth?state={state}&code_challenge={code_challenge}"

    def redeem(
        self, *, code: str, code_verifier: str, redirect_uri: str, nonce: str
    ) -> SignInTokens:
        if nonce != self.nonce:
            raise DirectoryRejectedError("nonce")
        return SignInTokens(self.signing_in, "refresh-1")

    def renew(self, refresh_token: str) -> str:
        if self.failure is not None:
            raise self.failure
        if self.sessions_over:
            raise SignInEndedError("over")
        return refresh_token

    def end(self, refresh_token: str) -> None:
        self.ended.append(refresh_token)

    def identity(self, subject: str) -> ExternalIdentity:
        return self.people[subject]

    def holders_of_code(self, employee_code: str) -> frozenset[str]:
        return frozenset(s for s, p in self.people.items() if employee_code in p.employee_codes)

    def close(self) -> None:
        pass
