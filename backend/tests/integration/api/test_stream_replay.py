"""Replay of the outbox events of a conversation after a reload or a reconnect (HO-013)."""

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

    assert before["first_unreported_event_id"] is None
    assert after["first_unreported_event_id"] == outbox_id(owner_session)
    again = alice.get(f"/conversations/{filed.public_id}").json()
    assert again["first_unreported_event_id"] == after["first_unreported_event_id"]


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

    header = read_stream(alice, filed.public_id, "?after_id=0", **{"Last-Event-ID": str(seen)})
    assert "approval_decided" not in header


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
