import asyncio
import threading

from helpdesk.api.errors import denial_response, status_of
from helpdesk.api.hub import EventHub
from helpdesk.core.errors import (
    DomainError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
    RateLimitedError,
    UnauthenticatedError,
)
from helpdesk.policy.decision import Decision


def test_an_event_published_from_another_thread_reaches_the_subscriber():
    hub = EventHub()

    async def run():
        subscription = hub.subscribe("room")
        threading.Thread(target=hub.publish, args=("room", {"type": "progress"})).start()
        got = await asyncio.wait_for(subscription.queue.get(), 2)
        subscription.close()
        return got

    assert asyncio.run(run()) == {"type": "progress"}


def test_a_room_only_hears_its_own_events():
    hub = EventHub()

    async def run():
        mine, other = hub.subscribe("mine"), hub.subscribe("other")
        hub.publish("mine", {"type": "reply"})
        await asyncio.sleep(0.05)
        return mine.queue.qsize(), other.queue.qsize()

    assert asyncio.run(run()) == (1, 0)


def test_publishing_after_a_subscriber_left_is_harmless():
    hub = EventHub()

    async def run():
        hub.subscribe("room").close()

    asyncio.run(run())
    hub.publish("room", {"type": "reply"})


def test_a_subscriber_whose_loop_has_closed_is_skipped():
    hub = EventHub()

    async def subscribe():
        return hub.subscribe("room")

    stale = asyncio.run(subscribe())
    hub.publish("room", {"type": "reply"})

    assert stale.queue.qsize() == 0


def test_domain_errors_map_to_distinct_statuses():
    assert status_of(NotFoundError("x", "m")) == 404
    assert status_of(ForbiddenError("x", "m")) == 403
    assert status_of(UnauthenticatedError("x", "m")) == 401
    assert status_of(RateLimitedError("x", "m")) == 429
    assert status_of(InvalidInputError("x", "m")) == 422
    # The name of the code plays no part.
    assert status_of(DomainError("invalid_ticket_transition", "m")) == 409
    assert status_of(DomainError("already_assigned", "m")) == 409


def test_a_denial_that_hides_the_thing_is_a_404():
    hidden = denial_response(Decision(outcome="denied", reason="actor_not_approver"))
    refused = denial_response(Decision(outcome="denied", reason="self_approval"))

    assert (hidden.status_code, refused.status_code) == (404, 403)


def test_only_ascii_digits_make_a_resume_id():
    from helpdesk.api.routers.events import parse_last_event_id

    assert parse_last_event_id("42") == 42
    assert parse_last_event_id("007") == 7
    for bad in (None, "", "\u00b2", "\u0663", "abc", "-1", "1 2", "4\n", "1" * 19):
        assert parse_last_event_id(bad) is None, bad
