"""Replay of the outbox events of a conversation after a reload or a reconnect (HO-013)."""

import pytest
from access_rows import conversation_for
from api_support import file_access_request, read_stream
from sqlalchemy import select

from helpdesk.models.conversations import ConversationEvent


def outbox_id(owner_session) -> int:
    owner_session.expire_all()
    return owner_session.scalars(select(ConversationEvent.id)).one()


def test_the_conversation_reports_where_the_outbox_stands(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    alice = api.browser_of(world.alice)
    before = alice.get(f"/conversations/{filed.public_id}").json()
    api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True, "note": "ok"}
    )

    after = alice.get(f"/conversations/{filed.public_id}").json()

    assert before["last_event_id"] == 0
    assert after["last_event_id"] == outbox_id(owner_session)


def test_a_new_conversation_starts_at_event_zero(api, world):
    assert api.browser().post("/conversations").json()["last_event_id"] == 0


def test_after_id_skips_the_events_the_client_has_seen(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True, "note": "ok"}
    )
    alice = api.browser_of(world.alice)
    seen = outbox_id(owner_session)

    assert "approval_decided" in read_stream(alice, filed.public_id)  # the old behaviour stays
    assert "approval_decided" not in read_stream(alice, filed.public_id, f"?after_id={seen}")
    assert "approval_decided" in read_stream(alice, filed.public_id, f"?after_id={seen - 1}")


def test_the_reconnect_header_wins_over_the_initial_after_id(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True, "note": "ok"}
    )
    alice = api.browser_of(world.alice)
    seen = outbox_id(owner_session)

    text = read_stream(alice, filed.public_id, "?after_id=0", **{"Last-Event-ID": str(seen)})

    assert "approval_decided" not in text


@pytest.mark.parametrize("value", ["-1", "abc", "99999999999999999999"])
def test_a_bad_after_id_is_rejected(api, world, owner_session, value):
    conversation = conversation_for(owner_session, world.alice)

    response = api.browser_of(world.alice).get(
        f"/conversations/{conversation.public_id}/events?after_id={value}"
    )

    assert response.status_code == 422


def test_after_id_does_not_open_someone_elses_conversation(api, world, owner_session):
    conversation = conversation_for(owner_session, world.alice)

    response = api.browser_of(world.bob).get(
        f"/conversations/{conversation.public_id}/events?after_id=0"
    )

    assert response.status_code == 404


def test_the_first_unreported_event_is_none_until_something_waits(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    alice = api.browser_of(world.alice)
    before = alice.get(f"/conversations/{filed.public_id}").json()
    api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True, "note": "ok"}
    )

    after = alice.get(f"/conversations/{filed.public_id}").json()

    assert before["first_unreported_event_id"] is None
    assert after["first_unreported_event_id"] == outbox_id(owner_session)


def test_a_new_conversation_has_no_unreported_event(api, world):
    assert api.browser().post("/conversations").json()["first_unreported_event_id"] is None


def test_streaming_from_before_the_first_unreported_event_shows_the_card(
    api, world, owner_session, rc
):
    filed = file_access_request(rc, owner_session, world)
    api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True, "note": "ok"}
    )
    alice = api.browser_of(world.alice)
    opened = alice.get(f"/conversations/{filed.public_id}").json()

    from_last = read_stream(alice, filed.public_id, f"?after_id={opened['last_event_id']}")
    from_before = read_stream(
        alice, filed.public_id, f"?after_id={opened['first_unreported_event_id'] - 1}"
    )

    assert "approval_decided" not in from_last
    assert "approval_decided" in from_before


def test_reading_the_conversation_does_not_mark_events_delivered(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True, "note": "ok"}
    )
    alice = api.browser_of(world.alice)

    alice.get(f"/conversations/{filed.public_id}")
    alice.get(f"/conversations/{filed.public_id}")

    owner_session.expire_all()
    assert owner_session.scalars(select(ConversationEvent.delivered_at)).one() is None
    assert alice.get(f"/conversations/{filed.public_id}").json()["first_unreported_event_id"]


def test_the_first_unreported_event_is_the_oldest_one_still_waiting(api, world, owner_session):
    conversation = conversation_for(owner_session, world.alice)
    rows = [
        ConversationEvent(
            conversation_id=conversation.id,
            kind="approval_decided",
            payload={},
            created_at=conversation.started_at,
            delivered_at=conversation.started_at if delivered else None,
        )
        for delivered in (True, False, False)
    ]
    owner_session.add_all(rows)
    owner_session.commit()

    opened = api.browser_of(world.alice).get(f"/conversations/{conversation.public_id}").json()

    assert opened["first_unreported_event_id"] == rows[1].id
    assert opened["last_event_id"] == rows[2].id
