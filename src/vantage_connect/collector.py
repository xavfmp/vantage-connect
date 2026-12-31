# SPDX-License-Identifier: 0BSD
"""The only component talking to the station: LOOP polling, archive catch-up, reconnection."""
import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from .calibration import Calibration
from .clock import check_and_sync, near_archive_boundary, seconds_to_slot
from .config import Settings
from .davis.client import DavisClient, StationError
from .davis.frames import FrameError
from .db import Database
from .state import LiveState

log = logging.getLogger(__name__)


ARCHIVE_MARGIN_S = 20  # time left to the station to store the record of an interval


class Collector:
    """Owns the station connection: archive catch-up, live readings, clock checks."""
    def __init__(self, settings: Settings, db: Database, state: LiveState,
                 client_factory: Callable[[], DavisClient],
                 backoff_s: tuple[float, float] = (1.0, 60.0),
                 catchup_interval_s: float = 300.0,
                 near_boundary: Callable[[datetime, int], bool] = near_archive_boundary,
                 catchup_chunk_pages: int = 20,
                 on_observation: Callable[[dict], Awaitable[None]] | None = None):
        self.settings, self.db, self.state = settings, db, state
        self._client_factory = client_factory
        self._backoff = backoff_s
        self._catchup_interval = catchup_interval_s
        self._near_boundary = near_boundary
        self._on_observation = on_observation
        self._chunk_pages = max(catchup_chunk_pages, 8)  # must exceed the 2 h re-read margin
        self._calibration = Calibration.parse(settings.calibration)
        self._tz = ZoneInfo(settings.station_tz)
        self._client: DavisClient | None = None
        self.interval_min = 5
        self._reached_ready = False

    async def _read_live(self) -> dict:
        (obs,) = await self._client.read_loops(1)
        return self._calibration.apply(obs)

    async def _store(self, rows: list[dict]) -> int:
        return await self.db.insert_archive([self._calibration.apply(r) for r in rows])

    async def catch_up(self) -> int:
        """Download archive records newer than the last stored one; returns rows inserted.

        Works in chunks; between chunks one live frame is read so the API keeps serving
        fresh data during a long catch-up and an interruption loses nothing.
        """
        assert self._client is not None
        self.state.health["catching_up"] = True
        total = 0
        try:
            while True:
                after = await self.db.latest_ts() or 0
                chunk = await self._client.dmpaft_chunk(after, self.interval_min, self._chunk_pages)
                inserted = await self._store(chunk.rows)
                if inserted == 0 and not chunk.complete:
                    # A console that does not find the requested date stamp dumps its whole
                    # memory, oldest first. The last stored record is a stamp it gave us.
                    chunk = await self._client.dmpaft_chunk(
                        after, self.interval_min, self._chunk_pages, margin_s=0)
                    inserted = await self._store(chunk.rows)
                total += inserted
                if chunk.complete:
                    break
                if inserted == 0:  # no progress: fall back to one uninterrupted download
                    log.warning("catch-up chunk made no progress, downloading the rest in one go")
                    rows = await self._client.dmpaft(after, self.interval_min)
                    total += await self._store(rows)
                    break
                log.info("catch-up: %d records stored so far (up to ts %s)", total,
                         chunk.rows[-1]["ts"])
                self.state.update(await self._read_live())
            if total:
                log.info("catch-up done: %d new archive records", total)
            return total
        finally:
            self.state.health["catching_up"] = False

    async def _clock_check(self) -> bool:
        """Run one clock check; returns True when it was skipped and should be retried soon."""
        assert self._client is not None
        now = datetime.now(self._tz)
        res = await check_and_sync(
            self._client, now, self.settings,
            near_boundary=self._near_boundary(now, self.interval_min),
            catching_up=self.state.health["catching_up"])
        h = self.state.health
        if res.drift_s is not None:
            h["clock_drift_s"] = res.drift_s
        if res.action == "synced":
            h["last_clock_sync"] = now.isoformat()
            log.info("station clock corrected (drift %.1f s)", res.drift_s)
        h["clock_warning"] = res.reason if res.action in ("too_large", "failed") else None
        return res.action == "skipped"

    async def run(self) -> None:
        """Run forever, reconnecting with exponential backoff after any failure."""
        delay = self._backoff[0]
        while True:
            try:
                await self._session()
            except (StationError, FrameError, OSError) as e:
                log.warning("station session ended: %s", e)
                self.state.health["last_error"] = str(e)
            except Exception as e:  # never let the collector die silently
                log.exception("unexpected error in the collector, restarting the session")
                self.state.health["last_error"] = f"{type(e).__name__}: {e}"
            finally:
                self.state.health["connected"] = False
                if self._client is not None:
                    await self._client.close()
                    self._client = None
            if self._reached_ready:  # the session got going: restart backoff from scratch
                delay = self._backoff[0]
            await asyncio.sleep(delay)
            delay = min(delay * 2, self._backoff[1])

    def catch_up_delay(self, now: float) -> float:
        """Wait before the next archive download: shortly after the current interval ends, when
        the station has written the record, and never longer than the catch-up period."""
        to_record = seconds_to_slot(now, self.interval_min * 60, ARCHIVE_MARGIN_S)
        return min(to_record, self._catchup_interval)

    async def _session(self) -> None:
        self._reached_ready = False
        self._client = self._client_factory()
        await self._client.connect()
        self.interval_min = await self._client.archive_period()
        self.state.health["connected"] = True
        self.state.health["last_error"] = None
        self._reached_ready = True
        await self.catch_up()
        next_catchup = time.monotonic() + self.catch_up_delay(time.time())
        next_clock = time.monotonic()
        while True:
            started = time.monotonic()
            obs = await self._read_live()
            self.state.update(obs)
            if self._on_observation is not None:
                try:
                    await self._on_observation(obs)
                except Exception:  # an output hook must never stop the collection
                    log.exception("observation hook failed")
            if self.settings.clock_sync and time.monotonic() >= next_clock:
                skipped = await self._clock_check()
                wait = 10 if skipped else self.settings.clock_check_interval
                next_clock = time.monotonic() + wait
            if time.monotonic() >= next_catchup:
                await self.catch_up()
                next_catchup = time.monotonic() + self.catch_up_delay(time.time())
            rest = self.settings.loop_interval_s - (time.monotonic() - started)
            if rest > 0:
                await asyncio.sleep(rest)
