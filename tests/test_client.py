# SPDX-License-Identifier: 0BSD
import asyncio
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from tests.fake_station import FakeStation
from vantage_connect.davis.client import DavisClient, StationError

PARIS = ZoneInfo("Europe/Paris")


def ts(y, mo, d, h, mi):
    return int(datetime(y, mo, d, h, mi, tzinfo=PARIS).timestamp())


@pytest.fixture
async def station():
    async with FakeStation() as fs:
        yield fs


async def make_client(fs, **kw) -> DavisClient:
    c = DavisClient("127.0.0.1", fs.port, "Europe/Paris", 0.2, timeout=1.0, **kw)
    await c.connect()
    return c


def fill(fs, n=12, start=datetime(2026, 7, 1, 12, 0)):
    for i in range(n):
        fs.add_record(start + timedelta(minutes=5 * i), temp_out_f=60 + i)


async def test_read_loops_merges_loop_and_loop2(station):
    c = await make_client(station)
    obs = await c.read_loops(2)
    await c.close()
    assert len(obs) == 2
    assert obs[0]["wind_gust_ms"] == pytest.approx(6.71, abs=0.01)
    assert obs[0]["temp_out_c"] == pytest.approx(20.22, abs=0.01)


async def test_archive_period(station):
    c = await make_client(station)
    assert await c.archive_period() == 5
    await c.close()


async def test_dmpaft_only_returns_records_after_stamp(station):
    fill(station, 12)
    c = await make_client(station)
    after = ts(2026, 7, 1, 12, 20)  # records at 12:25 .. 12:55 follow
    rows = await c.dmpaft(after, interval_min=5)
    await c.close()
    assert [r["ts"] for r in rows] == [ts(2026, 7, 1, 12, 25 + 5 * i) for i in range(7)]


async def test_dmpaft_with_nothing_new_returns_empty(station):
    fill(station, 3)
    c = await make_client(station)
    assert await c.dmpaft(ts(2026, 7, 1, 13, 0), interval_min=5) == []
    await c.close()


async def test_dmpaft_all_records_from_zero(station):
    fill(station, 12)
    c = await make_client(station)
    rows = await c.dmpaft(0, interval_min=5)
    await c.close()
    assert len(rows) == 12


async def test_connection_dropped_mid_page_raises_and_returns_nothing(station):
    fill(station, 12)
    station.drop_during_dmp_page = 1
    c = await make_client(station)
    with pytest.raises(StationError):
        await c.dmpaft(0, interval_min=5)


async def test_corrupted_page_is_retransmitted(station):
    fill(station, 12)
    station.corrupt_page_once = 0
    c = await make_client(station)
    rows = await c.dmpaft(0, interval_min=5)
    await c.close()
    assert len(rows) == 12


async def test_single_client_only(station):
    c1 = await make_client(station)
    await c1.wake()
    c2 = DavisClient("127.0.0.1", station.port, "Europe/Paris", 0.2, timeout=0.3)
    with pytest.raises(StationError):
        await c2.connect()
        await c2.wake()
    assert station.refused == 1
    await c1.close()


async def test_settime_then_gettime(station):
    c = await make_client(station)
    target = datetime(2030, 1, 2, 3, 4, 5)
    await c.settime(target)
    got = await c.gettime()
    await c.close()
    assert station.settime_calls == [target]
    assert abs((got.replace(tzinfo=None) - target).total_seconds()) < 3


async def test_unreachable_station_raises():
    c = DavisClient("127.0.0.1", 1, "Europe/Paris", 0.2, timeout=0.3)
    with pytest.raises(StationError):
        await c.connect()


async def test_dmpaft_chunk_stops_early_and_resumes_to_completion(station):
    fill(station, 60)
    c = await make_client(station)
    seen: dict[int, dict] = {}
    after, chunks = 0, 0
    while True:
        chunk = await c.dmpaft_chunk(after, 5, max_pages=8)
        chunks += 1
        seen.update({r["ts"]: r for r in chunk.rows})
        if chunk.complete:
            break
        assert chunk.rows, "an incomplete chunk must make progress"
        after = max(r["ts"] for r in chunk.rows)
        assert chunks < 10
    full = await c.dmpaft(0, interval_min=5)
    await c.close()
    assert chunks >= 2
    assert sorted(seen) == [r["ts"] for r in full] and len(full) == 60


async def test_dmpaft_chunk_is_complete_when_pages_fit(station):
    fill(station, 12)
    c = await make_client(station)
    chunk = await c.dmpaft_chunk(0, 5, max_pages=8)
    await c.close()
    assert chunk.complete is True and len(chunk.rows) == 12


async def test_connection_usable_after_aborted_chunk(station):
    fill(station, 60)
    c = await make_client(station)
    chunk = await c.dmpaft_chunk(0, 5, max_pages=2)
    assert chunk.complete is False
    obs = await c.read_loops(1)
    await c.close()
    assert obs[0]["temp_out_c"] == pytest.approx(20.22, abs=0.01)


async def test_wake_reports_a_console_that_answers_garbage():
    async def garbage(reader, writer):
        while await reader.readline():
            writer.write(b"xx")

    server = await asyncio.start_server(garbage, "127.0.0.1", 0)
    c = DavisClient("127.0.0.1", server.sockets[0].getsockname()[1], "Europe/Paris", 0.2, timeout=0.3)
    await c.connect()
    with pytest.raises(StationError, match="did not wake up"):
        await c.wake()
    await c.close()
    server.close()
