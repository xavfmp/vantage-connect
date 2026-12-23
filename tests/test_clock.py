# SPDX-License-Identifier: 0BSD
import asyncio
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from tests.fake_station import FakeStation
from vantage_connect.clock import check_and_sync, near_archive_boundary
from vantage_connect.collector import Collector
from vantage_connect.config import Settings
from vantage_connect.davis.client import DavisClient
from vantage_connect.db import Database
from vantage_connect.state import LiveState

PARIS = ZoneInfo("Europe/Paris")


def settings(port=1, **kw) -> Settings:
    base = dict(station_host="127.0.0.1", station_port=port, station_tz="Europe/Paris",
                elevation_m=0, clock_sync=True, clock_max_drift=5, loop_interval_s=0.01)
    base.update(kw)
    return Settings(**base)


@pytest.fixture
async def fs():
    async with FakeStation() as f:
        yield f


async def client_for(fs) -> DavisClient:
    c = DavisClient("127.0.0.1", fs.port, "Europe/Paris", 0.2, timeout=1.0)
    await c.connect()
    return c


async def run_check(fs, drift_s, **kw):
    fs.drift = timedelta(seconds=drift_s)
    c = await client_for(fs)
    args = dict(near_boundary=False, catching_up=False)
    args.update(kw)
    st = args.pop("settings", settings())
    res = await check_and_sync(c, datetime.now(PARIS), st, **args)
    after = await c.gettime()
    await c.close()
    return res, after


async def test_small_drift_is_left_alone(fs):
    res, _ = await run_check(fs, 2)
    assert res.action == "ok"
    assert fs.settime_calls == []


async def test_large_drift_is_corrected_and_verified(fs):
    res, after = await run_check(fs, 12)
    assert res.action == "synced"
    assert res.drift_s == pytest.approx(12, abs=1.5)
    assert len(fs.settime_calls) == 1
    assert abs((after - datetime.now(PARIS)).total_seconds()) < 2


async def test_negative_drift_is_corrected(fs):
    res, _ = await run_check(fs, -30)
    assert res.action == "synced"


async def test_sync_disabled_is_skipped(fs):
    res, _ = await run_check(fs, 60, settings=settings(clock_sync=False))
    assert res.action == "skipped"
    assert fs.settime_calls == []


async def test_skipped_while_catching_up(fs):
    res, _ = await run_check(fs, 60, catching_up=True)
    assert res.action == "skipped" and fs.settime_calls == []


async def test_skipped_near_archive_boundary(fs):
    res, _ = await run_check(fs, 60, near_boundary=True)
    assert res.action == "skipped" and fs.settime_calls == []


async def test_huge_drift_is_not_corrected(fs):
    res, _ = await run_check(fs, 7200)
    assert res.action == "too_large"
    assert fs.settime_calls == []


def test_near_archive_boundary():
    t = lambda m, s: datetime(2026, 7, 1, 12, m, s, tzinfo=PARIS)
    assert near_archive_boundary(t(10, 5), 5) is True    # 5 s after a boundary
    assert near_archive_boundary(t(14, 45), 5) is True   # 15 s before the next
    assert near_archive_boundary(t(12, 30), 5) is False
    assert near_archive_boundary(t(12, 30), 10) is False


async def test_collector_publishes_drift_and_syncs(tmp_path, fs):
    fs.drift = timedelta(seconds=45)
    db, state = Database(), LiveState()
    await db.open(str(tmp_path / "c.db"))
    s = settings(port=fs.port)
    c = Collector(s, db, state,
                  lambda: DavisClient(s.station_host, s.station_port, s.station_tz,
                                      s.rain_click_mm, timeout=0.5),
                  backoff_s=(0.05, 0.2), catchup_interval_s=60,
                  near_boundary=lambda now, interval: False)  # independent of wall-clock second
    task = asyncio.create_task(c.run())
    for _ in range(100):
        if state.health["last_clock_sync"]:
            break
        await asyncio.sleep(0.03)
    task.cancel()
    await db.close()
    assert state.health["last_clock_sync"] is not None
    assert state.health["clock_drift_s"] == pytest.approx(45, abs=2)
    assert len(fs.settime_calls) == 1
