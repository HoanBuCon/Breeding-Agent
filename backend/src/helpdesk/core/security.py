"""Secret hashing helpers: passwords (argon2), OTP codes (HMAC), random tokens (SHA-256).

Pure functions; keys and salts are always passed in. Nothing here logs or returns a secret that
was not asked for.
"""

import base64
import hashlib
import hmac

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

# argon2-cffi defaults (RFC 9106 low-memory profile); one shared, thread-safe instance.
_HASHER = PasswordHasher()

# Domain separation: the same server key is used for several purposes, and a value computed for
# one of them must never verify as another.
_LABEL_CODE = b"helpdesk/otp-code/v1"
_LABEL_PHONE_TOKEN = b"helpdesk/demo-phone-token/v1"

type Secret = str | bytes


def hash_password(password: str, *, salt: bytes | None = None) -> str:
    """Argon2id hash. ``salt`` is for reproducible demo data only; leave it out otherwise."""
    return _HASHER.hash(password, salt=salt)


def verify_password(password_hash: str | None, password: str) -> bool:
    """False for a missing hash (account without a password), a wrong password or a bad hash."""
    if password_hash is None:
        return False
    try:
        return _HASHER.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def _key(secret: Secret) -> bytes:
    key = secret.encode() if isinstance(secret, str) else secret
    if not key:
        raise ValueError("HMAC key must not be empty")
    return key


def _encode(label: bytes, parts: tuple[object, ...]) -> bytes:
    """Length-prefixed fields, so ('ab', 'c') and ('a', 'bc') can never produce the same input."""
    out = [len(label).to_bytes(4, "big"), label]
    for part in parts:
        data = str(part).encode()
        out += [len(data).to_bytes(4, "big"), data]
    return b"".join(out)


def hmac_code(secret: Secret, code: str, *context: str | int) -> str:
    """Hex HMAC-SHA256 of an OTP code bound to its context (challenge id, employee id, ...).

    A 6-digit code has only 10^6 values, so it is never stored as a plain hash.
    """
    return hmac.new(
        _key(secret), _encode(_LABEL_CODE, (code, *context)), hashlib.sha256
    ).hexdigest()


def verify_hmac_code(secret: Secret, code: str, expected: str, *context: str | int) -> bool:
    return hmac.compare_digest(hmac_code(secret, code, *context), expected)


def hash_token(token: str) -> str:
    """SHA-256 hex of a high-entropy random token (cookie, phone-page token); not for passwords."""
    return hashlib.sha256(token.encode()).hexdigest()


def demo_phone_token(secret: Secret, employee_code: str) -> str:
    """Reproducible phone-page token of an employee, so a demo CLI can print it while the
    database stores only ``hash_token(token)``. Not for production use."""
    digest = hmac.new(
        _key(secret), _encode(_LABEL_PHONE_TOKEN, (employee_code,)), hashlib.sha256
    ).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
