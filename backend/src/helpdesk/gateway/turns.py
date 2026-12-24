"""The turn token: how a callback of Agent 67 proves which turn it belongs to (FR-SVC-03).

The token is an HMAC over the conversation, the message, the document scope, the expiry and a
random id of the turn. It only works while Core holds that turn open, in this process.
"""

import base64
import hashlib
import hmac
import json
import string
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta

from helpdesk.contract.agent_client import DocumentScope
from helpdesk.contract.errors import TurnRejectedError
from helpdesk.core.clock import Clock
from helpdesk.core.rng import Rng

# Longer than the longest turn: 8 model steps of 3 attempts with a 60 second timeout each, plus
# the model calls of two document lookups.
TURN_LIFETIME = timedelta(minutes=30)

_KEY_LABEL = b"helpdesk/turn-token/v1"
_TURN_ID_LENGTH = 22
_TURN_ID_ALPHABET = string.ascii_letters + string.digits


@dataclass(frozen=True, slots=True)
class TurnClaims:
    conversation_id: int
    message_id: int | None
    turn_id: str


class OpenTurns:
    """Issues the tokens and knows which turns are still running. Safe to use from many threads."""

    def __init__(self, secret: str, clock: Clock, rng: Rng) -> None:
        self._key = hmac.new(secret.encode(), _KEY_LABEL, hashlib.sha256).digest()
        self._clock = clock
        self._rng = rng
        self._open: set[str] = set()
        self._guard = threading.Lock()

    @contextmanager
    def open(
        self, conversation_id: int, message_id: int | None, scope: DocumentScope
    ) -> Iterator[str]:
        """A token that is refused from the moment the block ends."""
        turn_id = self._rng.token(_TURN_ID_LENGTH, _TURN_ID_ALPHABET)
        claims = {
            "conversation_id": conversation_id,
            "message_id": message_id,
            "scope": asdict(scope),
            "expires_at": (self._clock.now() + TURN_LIFETIME).isoformat(),
            "turn_id": turn_id,
        }
        payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode()
        with self._guard:
            self._open.add(turn_id)
        try:
            yield f"{payload}.{self._signature(payload)}"
        finally:
            with self._guard:
                self._open.discard(turn_id)

    def verify(self, token: str) -> TurnClaims:
        """Raise ``TurnRejectedError`` for a token that is forged, expired or whose turn ended."""
        payload, _, signature = token.partition(".")
        if not hmac.compare_digest(signature.encode(), self._signature(payload).encode()):
            raise _rejected()
        claims = json.loads(base64.urlsafe_b64decode(payload))
        with self._guard:
            running = claims["turn_id"] in self._open
        if not running or self._clock.now() >= datetime.fromisoformat(claims["expires_at"]):
            raise _rejected()
        return TurnClaims(claims["conversation_id"], claims["message_id"], claims["turn_id"])

    def _signature(self, payload: str) -> str:
        return hmac.new(self._key, payload.encode(), hashlib.sha256).hexdigest()


def _rejected() -> TurnRejectedError:
    return TurnRejectedError("turn_rejected", "Mã lượt không hợp lệ hoặc đã hết hiệu lực.")
