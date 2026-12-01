"""Commit notifications shared by connected Reflex sessions in one backend."""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from threading import Lock
from typing import AsyncIterator, Iterable

@dataclass(eq=False)
class Subscription:
    loop: asyncio.AbstractEventLoop
    event: asyncio.Event
    topics: frozenset[str] | None = None
    revision: int = 0

class ChangeFeed:
    def __init__(self):
        self._lock = Lock()
        self._revision = 0
        self._listeners: set[Subscription] = set()

    @property
    def revision(self) -> int:
        with self._lock:
            return self._revision

    def publish(self, *topics: str) -> None:
        with self._lock:
            self._revision += 1
            listeners = tuple(subscriber for subscriber in self._listeners
                if not topics or subscriber.topics is None or subscriber.topics.intersection(topics))
            for subscriber in listeners:
                subscriber.revision = self._revision
        for subscriber in listeners:
            try:
                subscriber.loop.call_soon_threadsafe(subscriber.event.set)
            except RuntimeError:
                pass

    @asynccontextmanager
    async def subscribe(self, topics: Iterable[str] | None = None) -> AsyncIterator[Subscription]:
        subscriber = Subscription(asyncio.get_running_loop(), asyncio.Event(),
                                  frozenset(topics) if topics is not None else None)
        with self._lock:
            subscriber.revision = self._revision
            self._listeners.add(subscriber)
        try:
            yield subscriber
        finally:
            with self._lock:
                self._listeners.discard(subscriber)

    async def wait(self, subscriber: Subscription, previous: int, timeout: float = 15) -> int:
        subscriber.event.clear()
        with self._lock:
            revision = subscriber.revision
        if revision != previous:
            return revision
        try:
            await asyncio.wait_for(subscriber.event.wait(), timeout)
        except TimeoutError:
            pass
        with self._lock:
            return subscriber.revision

LIVE = ChangeFeed()
