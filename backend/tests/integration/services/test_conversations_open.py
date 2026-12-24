"""open_conversation and source_key."""

from company_rows import START
from sqlalchemy.orm import Session

from helpdesk.core.clock import FrozenClock
from helpdesk.core.rng import SeededRng
from helpdesk.core.security import hash_token
from helpdesk.services.conversation.conversations import open_conversation, source_key

SECRET = "s" * 40


def open_one(session: Session, rng: SeededRng, **values):
    return open_conversation(session, clock=FrozenClock(START), rng=rng, source_key="src", **values)


def test_conversation_stores_only_the_hash_of_its_access_token(session, seeded_rng):
    opened = open_one(session, seeded_rng)

    row = opened.conversation
    assert row.access_token_hash == hash_token(opened.access_token)
    assert opened.access_token not in (row.public_id, row.access_token_hash)
    assert len(opened.access_token) >= 43
    assert (row.status, row.agent_config, row.started_at, row.source_key) == (
        "active",
        "A1",
        START,
        "src",
    )
    assert row.authenticated_employee_id is None


def test_source_key_is_keyed_and_changes_with_cookie_and_network():
    key = source_key(SECRET, "cookie-1", "203.0.113.7")

    assert key == source_key(SECRET, "cookie-1", "203.0.113.200")  # same /24
    assert key != source_key("t" * 40, "cookie-1", "203.0.113.7")
    assert key != source_key(SECRET, "cookie-2", "203.0.113.7")
    assert key != source_key(SECRET, "cookie-1", "198.51.100.7")
    assert "cookie-1" not in key and "203.0.113" not in key
    v6 = source_key(SECRET, "c", "2001:db8:1:2::1")
    assert v6 == source_key(SECRET, "c", "2001:db8:1:9::7")
    assert v6 != source_key(SECRET, "c", "2001:db8:2::1")
