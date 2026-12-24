"""The identity token of Keycloak and what a refused token request means (FR-IDP-08)."""

import json
from typing import Any

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fake_keycloak import BASE, keycloak_settings
from jwt.algorithms import RSAAlgorithm

from helpdesk.core.clock import FrozenClock
from helpdesk.core.directory import DirectoryRejectedError, TemporaryDirectoryError
from helpdesk.core.sign_in import SignInEndedError
from helpdesk.integrations.keycloak_sign_in import KeycloakSignIn

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def sign_in_with(
    clock: FrozenClock, *, status: int = 200, signer: Any = KEY, **claims: Any
) -> KeycloakSignIn:
    now = int(clock.now().timestamp())
    token = jwt.encode(
        {
            "iss": f"{BASE}/realms/lab",
            "aud": "portal-web",
            "azp": "portal-web",
            "sub": "sub-1",
            "nonce": "n-1",
            "exp": now + 300,
            **claims,
        },
        signer,
        algorithm="RS256",
        headers={"kid": "k-1"},
    )
    public = json.loads(RSAAlgorithm.to_jwk(KEY.public_key()))

    def keycloak(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/certs"):
            return httpx.Response(200, json={"keys": [{**public, "kid": "k-1", "alg": "RS256"}]})
        return httpx.Response(status, json={"id_token": token, "refresh_token": "r-2"})

    settings = keycloak_settings(
        keycloak_portal_client_id="portal-web",
        keycloak_portal_client_secret="canary-portal",
    )
    return KeycloakSignIn(settings, clock, transport=httpx.MockTransport(keycloak))


def redeem(provider: KeycloakSignIn):
    return provider.redeem(code="c", code_verifier="v", redirect_uri="http://p/cb", nonce="n-1")


def test_a_token_that_holds_names_the_account(frozen_clock: FrozenClock) -> None:
    tokens = redeem(sign_in_with(frozen_clock))

    assert (tokens.subject, tokens.refresh_token) == ("sub-1", "r-2")


@pytest.mark.parametrize(
    "wrong",
    [
        {"signer": OTHER_KEY},
        {"iss": f"{BASE}/realms/other"},
        {"azp": "another-client"},
        {"exp": 0},
        {"nonce": "n-other"},
    ],
    ids=["signature", "issuer", "authorised_party", "expired", "nonce"],
)
def test_a_token_that_does_not_hold_is_refused(
    frozen_clock: FrozenClock, wrong: dict[str, Any]
) -> None:
    with pytest.raises(DirectoryRejectedError):
        redeem(sign_in_with(frozen_clock, **wrong))


@pytest.mark.parametrize(
    ("status", "error"), [(400, SignInEndedError), (401, TemporaryDirectoryError)]
)
def test_only_a_refused_token_says_the_sign_in_ended(
    frozen_clock: FrozenClock, status: int, error: type[Exception]
) -> None:
    with pytest.raises(error):
        sign_in_with(frozen_clock, status=status).renew("r-1")
