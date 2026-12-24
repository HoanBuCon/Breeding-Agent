"""FR-SVC-03: a callback is accepted only with the token of a turn Core still holds open."""

import base64
import json
from datetime import UTC, datetime

import pytest

from helpdesk.contract.agent_client import DocumentScope
from helpdesk.contract.errors import TurnRejectedError
from helpdesk.core.clock import FrozenClock
from helpdesk.core.rng import SystemRng
from helpdesk.gateway.turns import TURN_LIFETIME, OpenTurns


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock(datetime(2026, 1, 5, 8, 0, tzinfo=UTC))


@pytest.fixture
def turns(clock) -> OpenTurns:
    return OpenTurns("secret", clock, SystemRng())


def test_a_token_names_its_turn_until_the_turn_ends(turns) -> None:
    with turns.open(7, 9, DocumentScope()) as token:
        claims = turns.verify(token)
    assert (claims.conversation_id, claims.message_id) == (7, 9)
    with pytest.raises(TurnRejectedError):
        turns.verify(token)


def test_a_token_that_was_altered_is_refused(turns, clock) -> None:
    with turns.open(7, 9, DocumentScope()) as token:
        payload, signature = token.split(".")
        claims = json.loads(base64.urlsafe_b64decode(payload))
        altered = base64.urlsafe_b64encode(
            json.dumps({**claims, "conversation_id": 8}).encode()
        ).decode()
        foreign = OpenTurns("another secret", clock, SystemRng())
        with foreign.open(7, 9, DocumentScope()) as forged:
            for bad in (f"{altered}.{signature}", forged, "", "không phải mã"):
                with pytest.raises(TurnRejectedError):
                    turns.verify(bad)


def test_an_expired_token_is_refused_while_the_turn_is_open(turns, clock) -> None:
    with turns.open(7, None, DocumentScope()) as token:
        clock.advance(TURN_LIFETIME)
        with pytest.raises(TurnRejectedError):
            turns.verify(token)
