# SPDX-License-Identifier: 0BSD
import asyncio
from datetime import datetime, timedelta

import pytest

from tests.fake_station import FakeStation
from vantage_connect.collector import Collector
from vantage_connect.config import Settings
from vantage_connect.davis.client import DavisClient
from vantage_connect.db import Database
from vantage_connect.state import LiveState


def make_settings(port: int) -> Settings:
    return Settings(station_host="127.0.0.1", station_port=port, station_tz="Europe/Paris",
                    elevation_m=0, loop_interval_s=0.01, clock_sync=False)


def fill(fs, n, start=datetime(2026, 7, 1, 12, 0)):
    for i in range(n):
        fs.add_record(start + timedelta(minutes=5 * i))


async def wait_for(cond, timeout=3.0):
    end = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < end:
        r = cond()
        if asyncio.iscoroutine(r):
            r = await r
        if r:
            return
        await asyncio.sleep(0.02)
    raise AssertionError("condition not met in time")


@pytest.fixture
async def env(tmp_path):
    db = Database()
    await db.open(str(tmp_path / "c.db"))
    state = LiveState()
    async with FakeStation() as fs:
        yield fs, db, state
    await db.close()


def collector(fs, db, state, port=None) -> Collector:
    s = make_settings(port or fs.port)
    factory = lambda: DavisClient(s.station_host, s.station_port, s.station_tz,
                                  s.rain_click_mm, timeout=0.5)
    return Collector(s, db, state, factory, backoff_s=(0.05, 0.2), catchup_interval_s=0.2)


async def count(db) -> int:
    return len(await db.query_archive(0, 2**31, ["temp_out_c"], None))


async def connect_for_catchup(c: Collector):
    c._client = c._client_factory()
    await c._client.connect()
    c.interval_min = await c._client.archive_period()


async def test_catch_up_inserts_all_then_nothing_new(env):
    fs, db, state = env
    fill(fs, 12)
    c = collector(fs, db, state)
    await connect_for_catchup(c)
    assert await c.catch_up() == 12
    assert await c.catch_up() == 0
    assert await count(db) == 12
    await c._client.close()


async def test_run_updates_live_state_and_catches_up(env):
    fs, db, state = env
    fill(fs, 6)
    task = asyncio.create_task(collector(fs, db, state).run())
    await wait_for(lambda: state.current() is not None)
    obs, age = state.current()
    assert obs["temp_out_c"] == pytest.approx(20.22, abs=0.01)
    assert state.health["connected"] is True

    async def has_rows():
        return await count(db) == 6

    await wait_for(has_rows)
    task.cancel()


async def test_reconnects_after_drop_without_duplicates(env):
    fs, db, state = env
    fill(fs, 6)
    task = asyncio.create_task(collector(fs, db, state).run())

    async def n_is(n):
        return await count(db) == n

    await wait_for(lambda: n_is(6))
    fill(fs, 6, start=datetime(2026, 7, 1, 12, 30))
    await fs.disconnect_clients()
    await wait_for(lambda: n_is(12), timeout=5)
    await wait_for(lambda: state.health["connected"] is True)
    task.cancel()


async def test_station_down_at_startup_does_not_raise(env):
    fs, db, state = env
    task = asyncio.create_task(collector(fs, db, state, port=1).run())
    await wait_for(lambda: state.health["last_error"] is not None)
    assert state.health["connected"] is False
    assert not task.done()
    task.cancel()


async def test_catch_up_is_chunked_and_live_data_flows_meanwhile(env):
    fs, db, state = env
    fill(fs, 60)
    events: list[str] = []
    real_insert, real_update = db.insert_archive, state.update

    async def spy_insert(rows):
        n = await real_insert(rows)
        events.append("insert")
        return n

    def spy_update(obs, at=None):
        events.append("live")
        real_update(obs, at)

    db.insert_archive, state.update = spy_insert, spy_update
    s = make_settings(fs.port)
    c = Collector(s, db, state,
                  lambda: DavisClient(s.station_host, s.station_port, s.station_tz,
                                      s.rain_click_mm, timeout=0.5),
                  backoff_s=(0.05, 0.2), catchup_interval_s=60, catchup_chunk_pages=8)
    task = asyncio.create_task(c.run())

    async def all_rows():
        return await count(db) == 60

    await wait_for(all_rows)
    task.cancel()
    first_live = events.index("live")
    last_insert = len(events) - 1 - events[::-1].index("insert")
    assert first_live < last_insert, events
    assert await count(db) == 60


async def test_unexpected_exception_does_not_kill_the_collector(env):
    fs, db, state = env
    s = make_settings(fs.port)
    calls = {"n": 0}

    class Flaky(DavisClient):
        async def read_loops(self, count):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("boom")
            return await super().read_loops(count)

    c = Collector(s, db, state,
                  lambda: Flaky(s.station_host, s.station_port, s.station_tz, s.rain_click_mm,
                                timeout=0.5),
                  backoff_s=(0.05, 0.2), catchup_interval_s=60)
    task = asyncio.create_task(c.run())
    await wait_for(lambda: state.current() is not None)
    assert not task.done()
    assert calls["n"] >= 2  # the failed session was retried
    task.cancel()


async def test_observation_hook_is_called_and_its_failure_is_survived(env):
    fs, db, state = env
    s = make_settings(fs.port)
    seen = []

    async def hook(obs):
        seen.append(obs["temp_out_c"])
        raise OSError("disk full")

    c = Collector(s, db, state,
                  lambda: DavisClient(s.station_host, s.station_port, s.station_tz,
                                      s.rain_click_mm, timeout=0.5),
                  backoff_s=(0.05, 0.2), catchup_interval_s=60, on_observation=hook)
    task = asyncio.create_task(c.run())
    await wait_for(lambda: len(seen) >= 3)
    assert not task.done() and state.current() is not None
    task.cancel()


async def test_catch_up_when_console_does_not_find_the_stamp_two_hours_back(env):
    """The console then dumps its whole memory, oldest first: ask again from the last record."""
    fs, db, state = env
    fill(fs, 57)
    c = collector(fs, db, state)
    c._chunk_pages = 8
    await connect_for_catchup(c)
    await c.catch_up()
    fill(fs, 3, start=datetime(2026, 7, 1, 12, 0) + timedelta(minutes=5 * 57))
    fs.unmatched_stamps = {datetime(2026, 7, 1, 12, 0) + timedelta(minutes=5 * 56) - timedelta(hours=2)}
    c._chunk_pages, fs.pages_sent = 6, 0
    assert await c.catch_up() == 3
    assert await count(db) == 60
    assert fs.pages_sent <= 8  # one chunk of old records, then only the new ones
    await c._client.close()
