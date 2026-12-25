"""Input filter for OTP codes and temporary passwords typed into chat (BR-14, ADR-017 item 5).

Runs in the API before the text reaches the graph, so a secret never lands in ``messages`` or
in a LangGraph checkpoint. Two layers:

* exact: a six-digit token that matches an active OTP of the conversation or of an employee
  tied to it (by HMAC), or a token equal to an active temporary password. Six digits that match
  nothing, such as a ticket number, are left alone.
* heuristic: the word after "mật khẩu là", "password:", "pass" and the like. A real password
  typed with no such context can get through; the report states that limit.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.security import hmac_code
from helpdesk.models.conversations import Conversation
from helpdesk.models.enums import AuditOutcome, DeviceMessageKind, OtpStatus
from helpdesk.models.org import DeviceMessage, OtpChallenge, RegisteredDevice
from helpdesk.policy.context import ActionContext
from helpdesk.services import audit
from helpdesk.services.identity.accounts import TEMP_PASSWORD_PREFIX
from helpdesk.services.identity.verification import OTP_LENGTH, line_after_prefix

MASK = "[đã ẩn]"
REDACT_ACTION = "secret_filter.redact"

# Six digits, each pair optionally split by one space, dot or hyphen ("12 34 56", "123-456").
_OTP_CANDIDATE = re.compile(r"(?<!\d)(?:\d[ \t.\-]?){5}\d(?!\d)")
_WORD = re.compile(r"[A-Za-z0-9]+")
_MIN_PASSWORD_LENGTH = 8

_CREDENTIAL_WORDS = (
    r"(?:(?:mật\s*khẩu|mk)(?:\s+(?:mới|tạm|cũ|hiện\s+tại|đăng\s+nhập))*(?:\s+của\s+\w+)?"
    r"|mat\s*khau|password|passwd|pwd|pass)"
)
_PASSWORD_HINT = re.compile(
    rf"(?P<label>\b{_CREDENTIAL_WORDS}\b(?:\s+(?P<copula>là|la|is)\s+|\s*[=:]\s*))"
    rf"(?!{re.escape(MASK)}|(?:gì|gi|sao|bao|what)\b)(?P<secret>\S+)",
    re.IGNORECASE,
)

# "đặt lại mật khẩu là xong": after "là" an ordinary word often follows, not a password.
_MAX_PLAIN_WORD_LENGTH = 5


@dataclass(frozen=True, slots=True)
class Redaction:
    text: str
    redacted: bool


def _related_employee_ids(
    conversation: Conversation, challenge_owners: list[int | None]
) -> set[int]:
    ids = {
        conversation.authenticated_employee_id,
        conversation.verified_employee_id,
        conversation.claimed_employee_id,
        *challenge_owners,
    }
    return {employee_id for employee_id in ids if employee_id is not None}


def _active_challenges(
    session: Session, conversation_id: int | None, employee_ids: set[int], now: datetime
) -> list[OtpChallenge]:
    return list(
        session.scalars(
            select(OtpChallenge).where(
                OtpChallenge.status == OtpStatus.PENDING.value,
                OtpChallenge.expires_at > now,
                (OtpChallenge.conversation_id == conversation_id)
                | OtpChallenge.employee_id.in_(employee_ids),
            )
        )
    )


def _active_temporary_passwords(session: Session, employee_ids: set[int]) -> set[str]:
    bodies = session.scalars(
        select(DeviceMessage.body)
        .join(RegisteredDevice, RegisteredDevice.id == DeviceMessage.device_id)
        .where(
            RegisteredDevice.employee_id.in_(employee_ids),
            DeviceMessage.kind == DeviceMessageKind.TEMP_PASSWORD.value,
            DeviceMessage.body.is_not(None),
        )
    )
    found = (line_after_prefix(body, TEMP_PASSWORD_PREFIX) for body in bodies)
    return {password for password in found if password}


def _mask_if(text: str, pattern: re.Pattern[str], is_secret: Callable[[str], bool]) -> str:
    def replace(match: re.Match[str]) -> str:
        return MASK if is_secret(match.group()) else match.group()

    return pattern.sub(replace, text)


def _mask_otps(text: str, challenges: list[OtpChallenge], secret: str) -> str:
    def is_active_code(candidate: str) -> bool:
        digits = re.sub(r"\D", "", candidate)
        return len(digits) == OTP_LENGTH and any(
            hmac_code(secret, digits, c.id, c.conversation_id) == c.code_hash for c in challenges
        )

    return _mask_if(text, _OTP_CANDIDATE, is_active_code)


def _mask_temporary_passwords(text: str, passwords: set[str]) -> str:
    return _mask_if(text, _WORD, lambda word: word in passwords)


def _looks_like_password(word: str) -> bool:
    return (
        len(word) >= _MIN_PASSWORD_LENGTH
        and any(c.isdigit() for c in word)
        and any(c.isalpha() for c in word)
    )


def _is_plain_word(token: str) -> bool:
    """A short lowercase word, or one with Vietnamese letters. Company passwords have at least
    12 characters (CS-001), so hiding these would only garble the sentence."""
    word = token.rstrip(".,;?!")
    return (
        word.isalpha()
        and word.islower()
        and (len(word) <= _MAX_PLAIN_WORD_LENGTH or not word.isascii())
    )


def _mask_password_hints(text: str, *, only_password_like: bool) -> str:
    def replace(match: re.Match[str]) -> str:
        if match["copula"] and _is_plain_word(match["secret"]):
            return match.group()
        if only_password_like and not _looks_like_password(match["secret"]):
            return match.group()
        return f"{match['label']}{MASK}"

    return _PASSWORD_HINT.sub(replace, text)


def redact_secrets(
    session: Session,
    conversation_id: int | None,
    text: str,
    *,
    clock: Clock,
    secret: str,
    only_password_like: bool = False,
    employee_id: int | None = None,
) -> Redaction:
    """The text with secrets replaced by ``[đã ẩn]``. When something was hidden, an audit row is
    written (without the secret) in the caller's transaction.

    ``only_password_like`` is for the assistant's own answers: there the heuristic hides a word
    only when it mixes letters and digits, so "Mật khẩu: tối thiểu 12 ký tự" stays whole.

    ``employee_id`` is the author of a text written outside a conversation, whose active codes
    and temporary password are then looked for as well.
    """
    layers: list[str] = []
    result = text
    conversation = None if conversation_id is None else session.get(Conversation, conversation_id)
    employee_ids = set() if employee_id is None else {employee_id}
    if conversation is not None:
        owners = list(
            session.scalars(
                select(OtpChallenge.employee_id).where(
                    OtpChallenge.conversation_id == conversation_id
                )
            )
        )
        employee_ids |= _related_employee_ids(conversation, owners)
    if conversation is not None or employee_ids:
        if _OTP_CANDIDATE.search(result):
            challenges = _active_challenges(session, conversation_id, employee_ids, clock.now())
            result = _apply(layers, "otp", result, _mask_otps(result, challenges, secret))
        if any(len(word) >= _MIN_PASSWORD_LENGTH for word in _WORD.findall(result)):
            passwords = _active_temporary_passwords(session, employee_ids)
            masked = _mask_temporary_passwords(result, passwords)
            result = _apply(layers, "temp_password", result, masked)
    hinted = _mask_password_hints(result, only_password_like=only_password_like)
    result = _apply(layers, "password_hint", result, hinted)

    if layers:
        audit.record(
            session,
            clock,
            ActionContext(channel="system", conversation_id=conversation_id),
            action=REDACT_ACTION,
            target_type="conversation",
            target_id=conversation_id,
            outcome=AuditOutcome.SUCCESS,
            details={"layers": layers},
        )
    return Redaction(result, bool(layers))


def _apply(layers: list[str], name: str, before: str, after: str) -> str:
    if after != before:
        layers.append(name)
    return after
