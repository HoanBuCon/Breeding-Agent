import pytest

from helpdesk.core.security import (
    demo_phone_token,
    hash_password,
    hash_token,
    hmac_code,
    verify_hmac_code,
    verify_password,
)

SECRET = "k" * 32


def test_password_round_trip_and_wrong_password() -> None:
    hashed = hash_password("Mật khẩu 123!")
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, "Mật khẩu 123!")
    assert not verify_password(hashed, "mật khẩu 123!")


def test_verify_password_without_hash_or_with_garbage_is_false() -> None:
    assert not verify_password(None, "anything")
    assert not verify_password("", "anything")
    assert not verify_password("not-a-hash", "anything")


def test_password_hash_is_salted_unless_a_salt_is_given() -> None:
    assert hash_password("x") != hash_password("x")
    assert hash_password("x", salt=b"fixed-salt-123") == hash_password("x", salt=b"fixed-salt-123")


def test_hmac_code_is_bound_to_code_secret_and_context() -> None:
    base = hmac_code(SECRET, "123456", "challenge:7", "NV0001")
    assert base == hmac_code(SECRET, "123456", "challenge:7", "NV0001")
    assert len(base) == 64
    assert base != hmac_code(SECRET, "123457", "challenge:7", "NV0001")
    assert base != hmac_code("j" * 32, "123456", "challenge:7", "NV0001")
    assert base != hmac_code(SECRET, "123456", "challenge:8", "NV0001")
    assert base != hmac_code(SECRET, "123456", "challenge:7", "NV0002")


def test_hmac_context_is_unambiguous() -> None:
    # Naive concatenation would make these two identical.
    assert hmac_code(SECRET, "1", "ab", "c") != hmac_code(SECRET, "1", "a", "bc")
    assert hmac_code(SECRET, "12", "3") != hmac_code(SECRET, "1", "23")
    assert hmac_code(SECRET, "1", 12) == hmac_code(SECRET, "1", "12")


def test_verify_hmac_code() -> None:
    stored = hmac_code(SECRET, "654321", 5)
    assert verify_hmac_code(SECRET, "654321", stored, 5)
    assert not verify_hmac_code(SECRET, "654322", stored, 5)
    assert not verify_hmac_code(SECRET, "654321", stored, 6)
    assert not verify_hmac_code(SECRET, "654321", "0" * 64, 5)


def test_empty_secret_is_rejected() -> None:
    with pytest.raises(ValueError, match="empty"):
        hmac_code("", "123456")


def test_hash_token_is_plain_sha256_hex() -> None:
    assert hash_token("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_demo_phone_token_is_reproducible_and_separated_from_otp_hmac() -> None:
    token = demo_phone_token(SECRET, "NV0001")
    assert token == demo_phone_token(SECRET, "NV0001")
    assert token != demo_phone_token(SECRET, "NV0002")
    assert token != demo_phone_token("j" * 32, "NV0001")
    assert len(token) == 43 and token.isascii()
    # domain separation: never equal to an OTP HMAC over the same input
    assert hash_token(token) != hmac_code(SECRET, "NV0001")
