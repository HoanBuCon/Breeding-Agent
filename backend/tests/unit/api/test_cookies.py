import pytest
from fastapi import Response

from helpdesk.api.security import (
    ConversationCookie,
    SessionClaims,
    SessionCodec,
    set_http_only_cookie,
)

SECRET = "unit-test-secret-" + "k" * 32


def test_a_session_cookie_round_trips():
    codec = SessionCodec(SECRET, 3600)

    assert codec.decode(codec.encode(SessionClaims(7, 99))) == SessionClaims(7, 99)


def test_a_session_cookie_signed_with_another_key_is_rejected():
    forged = SessionCodec("another-secret-" + "z" * 32, 3600).encode(SessionClaims(7, 99))

    assert SessionCodec(SECRET, 3600).decode(forged) is None


def test_a_session_cookie_cannot_be_read_as_a_conversation_cookie_and_back():
    session_cookie = SessionCodec(SECRET, 3600).encode(SessionClaims(7, 99))
    conversation_cookie = ConversationCookie(SECRET).add(None, "abc", "token")

    assert ConversationCookie(SECRET).decode(session_cookie) == {}
    assert SessionCodec(SECRET, 3600).decode(conversation_cookie) is None


def test_an_old_session_cookie_expires():
    codec = SessionCodec(SECRET, -1)  # every cookie is already older than the allowed age
    cookie = codec.encode(SessionClaims(7, 99))

    assert codec.decode(cookie) is None


def test_a_tampered_conversation_cookie_gives_nothing():
    codec = ConversationCookie(SECRET)
    value = codec.add(None, "id1", "token")

    assert codec.decode(value[:-2] + "xx") == {}


@pytest.mark.parametrize("secure", [True, False])
def test_a_cookie_is_secure_when_the_deployment_says_so(secure):
    response = Response()

    set_http_only_cookie(response, "c", "v", max_age=60, secure=secure)

    header = response.headers["set-cookie"].lower()
    assert ("secure" in header) is secure
    assert "httponly" in header
    assert "path=/" in header
