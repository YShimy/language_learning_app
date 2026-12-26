"""Limits on how often something may happen, against password guessing and floods.

Kept in memory: there is one API process, and a restart that forgets the counts
gives an attacker little. Several replicas would need a shared store.
"""

import time
from collections import deque
from collections.abc import Callable
from threading import Lock

MAX_KEYS = 10_000  # so that made-up usernames or addresses can't fill the memory


class Throttle:
    """At most ``limit`` events per key in any ``seconds`` window."""

    def __init__(self, limit: int, seconds: int, clock: Callable[[], float] = time.monotonic):
        self.limit, self.seconds, self.clock = limit, seconds, clock
        self._events: dict[str, deque[float]] = {}
        self._lock = Lock()

    def _recent(self, key: str) -> deque[float]:
        events = self._events.get(key, deque())
        while events and events[0] <= self.clock() - self.seconds:
            events.popleft()
        return events

    def wait(self, key: str) -> int:
        """Seconds until this key may try again; 0 = now."""
        with self._lock:
            events = self._recent(key)
            if len(events) < self.limit:
                return 0
            return max(1, int(events[0] + self.seconds - self.clock()) + 1)

    def add(self, key: str) -> None:
        with self._lock:
            events = self._recent(key)
            events.append(self.clock())
            if key not in self._events and len(self._events) >= MAX_KEYS:
                self._events = {k: e for k, e in self._events.items() if self._recent(k)}
                while len(self._events) >= MAX_KEYS:
                    self._events.pop(next(iter(self._events)))
            self._events[key] = events

    def clear(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._events.clear()
            else:
                self._events.pop(key, None)
