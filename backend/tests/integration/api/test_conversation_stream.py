import asyncio
import threading
import time

from api_support import RecordingHub, build_harness, file_access_request
from sqlalchemy import select

from helpdesk.agent.llm.fake import text_reply
from helpdesk.api.deps import OwnedConversation
from helpdesk.api.routers.events import event_stream
from helpdesk.models.conversations import ConversationEvent
from helpdesk.services.conversation import events


def read_stream(browser, public_id, **headers) -> str:
    with browser.http.stream("GET", f"/api/conversations/{public_id}/events", headers=headers) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        return "".join(r.iter_text())


def decide(browser, number, *, approve=True):
    return browser.post(f"/approvals/{number}/decision", {"approve": approve, "note": "Đồng ý."})


def test_only_the_owner_may_watch_a_conversation(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)

    assert api.browser().get(f"/conversations/{filed.public_id}/events").status_code == 404
    assert (
        api.browser_of(world.bob).get(f"/conversations/{filed.public_id}/events").status_code == 404
    )


def test_an_approval_reaches_the_watching_conversation_with_its_id(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    assert decide(api.browser_of(world.owner), filed.approval_number).status_code == 200

    text = read_stream(api.browser_of(world.alice), filed.public_id)

    assert "event: approval_decided" in text
    assert f'"approval_number": "{filed.approval_number}"' in text
    assert '"outcome": "executed"' in text
    assert "\nid: " in text


def test_an_approval_that_happens_while_watching_is_pushed(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    # The default 0.6 s stream can end before a slow machine has committed the decision.
    api.core.api.sse_max_seconds = 4.0
    seen: list[str] = []
    alice = api.browser_of(world.alice)
    watcher = threading.Thread(target=lambda: seen.append(read_stream(alice, filed.public_id)))
    watcher.start()
    time.sleep(0.2)

    decide(api.browser_of(world.owner), filed.approval_number)
    watcher.join(timeout=15)

    assert "event: approval_decided" in seen[0]


def test_reconnecting_with_last_event_id_does_not_replay(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    decide(api.browser_of(world.owner), filed.approval_number)
    alice = api.browser_of(world.alice)
    first = read_stream(alice, filed.public_id)
    last_id = first.split("id: ")[1].split("\n")[0]

    again = read_stream(alice, filed.public_id, **{"Last-Event-ID": last_id})

    assert "approval_decided" not in again


def test_an_event_the_agent_already_reported_is_not_sent_again(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    decide(api.browser_of(world.owner), filed.approval_number)
    with rc.session_factory() as session:
        conversation_id = session.scalars(select(ConversationEvent.conversation_id)).first()
        assert conversation_id is not None
        events.take_undelivered(session, rc.clock, conversation_id)
        session.commit()

    text = read_stream(api.browser_of(world.alice), filed.public_id)

    assert "approval_decided" not in text


def test_watching_does_not_mark_the_event_delivered(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    decide(api.browser_of(world.owner), filed.approval_number)

    read_stream(api.browser_of(world.alice), filed.public_id)

    owner_session.expire_all()
    rows = owner_session.scalars(select(ConversationEvent)).all()
    assert rows
    assert all(row.delivered_at is None for row in rows)


def test_progress_published_to_the_hub_is_streamed(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    core = api.core

    async def watch() -> list[str]:
        with rc.session_factory() as session:
            from helpdesk.services.conversation import conversations

            row = conversations.find_by_public_id(session, filed.public_id)
            assert row is not None
            owned = OwnedConversation(row.id, row.public_id, row.status)
        stream = event_stream(core, owned, 0)
        opening = await anext(stream)
        core.hub.publish(filed.public_id, {"type": "progress", "label": "Đang tra cứu"})
        pushed = await asyncio.wait_for(anext(stream), 3)
        await stream.aclose()
        return [opening, pushed]

    opening, pushed = asyncio.run(watch())

    assert opening.startswith("retry:")
    assert pushed.startswith("event: progress")
    assert "Đang tra cứu" in pushed


def test_a_turn_announces_its_progress_and_its_reply_on_the_hub(rc, world):
    hub = RecordingHub()
    harness = build_harness(rc, [text_reply("Xin chào!")], hub=hub)
    alice = harness.browser_of(world.alice)
    public_id = alice.post("/conversations").json()["public_id"]

    alice.post(f"/conversations/{public_id}/messages", {"text": "chào"})

    kinds = [event["type"] for room, event in hub.published if room == public_id]
    assert kinds[-1] == "reply"
    assert hub.published[-1][1]["reply"] == "Xin chào!"


def test_the_stream_of_one_conversation_never_carries_another_ones_events(
    api, world, owner_session, rc
):
    filed = file_access_request(rc, owner_session, world)
    decide(api.browser_of(world.owner), filed.approval_number)
    bob = api.browser_of(world.bob)
    bobs = bob.post("/conversations").json()["public_id"]

    assert "approval_decided" not in read_stream(bob, bobs)
    assert "approval_decided" not in read_stream(bob, bobs, **{"Last-Event-ID": "0"})


def test_a_rejection_reaches_the_watching_requester_with_its_reason(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    reason = "Không đúng phòng ban"
    api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": False, "note": reason}
    )

    text = read_stream(api.browser_of(world.alice), filed.public_id)

    assert '"outcome": "rejected"' in text
    assert f'"rejection_reason": "{reason}"' in text


def test_the_note_of_an_approval_is_not_streamed_to_the_requester(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision",
        {"approve": True, "note": "Ghi chú riêng của người duyệt"},
    )

    text = read_stream(api.browser_of(world.alice), filed.public_id)

    assert "approval_decided" in text
    assert "Ghi chú riêng" not in text
    assert "rejection_reason" not in text
