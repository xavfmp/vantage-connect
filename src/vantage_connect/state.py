# SPDX-License-Identifier: 0BSD
"""In-memory live state shared between the collector (writer) and the API (readers)."""
import asyncio
import time


class Subscription:
    """Async iterator over observations published after subscribing."""
    def __init__(self, state: "LiveState", queue: asyncio.Queue):
        self._state, self._queue = state, queue

    def __aiter__(self) -> "Subscription":
        return self

    async def __anext__(self) -> dict:
        return await self._queue.get()

    def close(self) -> None:
        """Stop receiving observations."""
        self._state._subs.discard(self._queue)


class LiveState:
    """Latest observation, health flags and publish/subscribe for streaming clients."""
    def __init__(self, queue_size: int = 16):
        self._queue_size = queue_size
        self._obs: dict | None = None
        self._at = 0.0
        self._subs: set[asyncio.Queue] = set()
        self.health: dict = {
            "connected": False,
            "last_error": None,
            "clock_drift_s": None,
            "last_clock_sync": None,
            "catching_up": False,
            "clock_warning": None,
        }

    def update(self, obs: dict, at: float | None = None) -> None:
        """Store a new observation and publish it to all subscribers."""
        self._obs = obs
        self._at = time.time() if at is None else at
        for q in self._subs:
            if q.full():  # slow client: drop its oldest frame, never block the collector
                q.get_nowait()
            q.put_nowait(obs)

    def current(self, now: float | None = None) -> tuple[dict, float] | None:
        """(observation, age in seconds), or None before the first reading."""
        if self._obs is None:
            return None
        return self._obs, (time.time() if now is None else now) - self._at

    def subscribe(self) -> Subscription:
        """Register a new subscriber."""
        q: asyncio.Queue = asyncio.Queue(self._queue_size)
        self._subs.add(q)
        return Subscription(self, q)

    def health_snapshot(self) -> dict:
        """Copy of the health flags plus the age of the last frame."""
        cur = self.current()
        return {**self.health, "last_frame_age_s": None if cur is None else cur[1]}
