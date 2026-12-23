"""open_conversation and source_key."""

from company_rows import START, build_world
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


def test_each_conversation_gets_its_own_token_and_public_id(session, seeded_rng):
    first, second = open_one(session, seeded_rng), open_one(session, seeded_rng)

    assert first.access_token != second.access_token
    assert first.conversation.public_id != second.conversation.public_id


def test_same_seed_gives_the_same_tokens(session):
    tokens = []
    for _ in range(2):
        with session.begin_nested() as attempt:  # same public id twice would collide
            tokens.append(open_one(session, SeededRng("fixed")).access_token)
            attempt.rollback()

    assert tokens[0] == tokens[1]


def test_logged_in_conversation_records_the_employee(owner_session, session, seeded_rng):
    world = build_world(owner_session)

    opened = open_one(session, seeded_rng, authenticated_employee_id=world.alice.id)

    assert opened.conversation.authenticated_employee_id == world.alice.id


def test_source_key_is_stable_and_keyed():
    key = source_key(SECRET, "cookie-1", "203.0.113.7")

    assert key == source_key(SECRET, "cookie-1", "203.0.113.7")
    assert key != source_key("t" * 40, "cookie-1", "203.0.113.7")
    assert "cookie-1" not in key
    assert "203.0.113" not in key


def test_source_key_changes_with_cookie_and_network():
    base = source_key(SECRET, "cookie-1", "203.0.113.7")

    assert base != source_key(SECRET, "cookie-2", "203.0.113.7")
    assert base != source_key(SECRET, "cookie-1", "198.51.100.7")


def test_hosts_of_one_network_share_a_source():
    assert source_key(SECRET, "c", "203.0.113.7") == source_key(SECRET, "c", "203.0.113.200")
    assert source_key(SECRET, "c", "2001:db8:1:2::1") == source_key(SECRET, "c", "2001:db8:1:9::7")
    assert source_key(SECRET, "c", "2001:db8:1::1") != source_key(SECRET, "c", "2001:db8:2::1")


def test_unparsable_address_still_gives_a_key():
    assert source_key(SECRET, "c", "not-an-ip") == source_key(SECRET, "c", "")
