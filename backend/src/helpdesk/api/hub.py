"""In-process fan-out of turn progress to the event streams of a conversation.

A turn runs in a worker thread of the request that sent the message, while the browser watches
the conversation through another request (``GET /conversations/{id}/events``). The hub carries
the progress events and the final reply from the first to the second. Nothing here is stored:
what must survive a reconnect is in the outbox table (``conversation_events``).

It lives in one process. Running several workers would need a shared channel such as PostgreSQL
``LISTEN``, which the single-laptop deployment of ARCHITECTURE section 7 does not.
"""

import asyncio
import threading
from typing import Any

Event = dict[str, Any]


class Subscription:
    def __init__(self, hub: "EventHub", public_id: str) -> None:
        self._hub = hub
        self.public_id = public_id
        self.loop = asyncio.get_running_loop()
        self.queue: asyncio.Queue[Event] = asyncio.Queue()

    def close(self) -> None:
        self._hub.unsubscribe(self)


class EventHub:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscriptions: dict[str, set[Subscription]] = {}

    def subscribe(self, public_id: str) -> Subscription:
        """Call from the event loop; the subscription delivers into that loop."""
        subscription = Subscription(self, public_id)
        with self._lock:
            self._subscriptions.setdefault(public_id, set()).add(subscription)
        return subscription

    def unsubscribe(self, subscription: Subscription) -> None:
        with self._lock:
            watching = self._subscriptions.get(subscription.public_id)
            if watching is not None:
                watching.discard(subscription)
                if not watching:
                    del self._subscriptions[subscription.public_id]

    def publish(self, public_id: str, event: Event) -> None:
        """Safe from any thread. A stream whose loop has closed is skipped: it is going away."""
        with self._lock:
            watching = list(self._subscriptions.get(public_id, ()))
        for subscription in watching:
            try:
                subscription.loop.call_soon_threadsafe(subscription.queue.put_nowait, event)
            except RuntimeError:
                continue
