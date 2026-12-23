# SPDX-License-Identifier: 0BSD
import asyncio
import socket
from datetime import datetime, timedelta

import httpx
import pytest
import uvicorn

from tests.fake_station import FakeStation
from vantage_connect.api import create_app
from vantage_connect.collector import Collector
from vantage_connect.config import Settings
from vantage_connect.davis.client import DavisClient
from vantage_connect.db import Database
from vantage_connect.state import LiveState


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def wait_for(cond, timeout=5.0):
    end = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < end:
        if await cond():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("condition not met in time")


async def test_full_stack_against_fake_station(tmp_path):
    async with FakeStation() as fs:
        start = datetime(2026, 7, 1, 12, 0)
        for i in range(6):
            fs.add_record(start + timedelta(minutes=5 * i))
        s = Settings(station_host="127.0.0.1", station_port=fs.port, station_tz="Europe/Paris",
                     elevation_m=0, db_path=str(tmp_path / "e2e.db"), loop_interval_s=0.05,
                     clock_sync=False)
        db, state = Database(), LiveState()
        collector = Collector(
            s, db, state,
            lambda: DavisClient(s.station_host, s.station_port, s.station_tz, s.rain_click_mm,
                                timeout=0.5),
            backoff_s=(0.05, 0.2), catchup_interval_s=0.3)
        port = free_port()
        server = uvicorn.Server(uvicorn.Config(create_app(s, db, state, collector),
                                               host="127.0.0.1", port=port, log_level="warning"))
        task = asyncio.create_task(server.serve())
        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as c:
            async def connected():
                try:
                    return (await c.get("/api/health")).json()["connected"]
                except httpx.HTTPError:
                    return False

            await wait_for(connected)

            async def has_current():
                return (await c.get("/api/current")).status_code == 200

            await wait_for(has_current)
            cur = (await c.get("/api/current")).json()["values"]
            assert cur["dew_point_c"] == pytest.approx(10.8, abs=0.5)

            async def n_rows(n):
                rows = (await c.get("/api/archive", params={"from": "2026-06-30T00:00:00",
                                                           "to": "2026-07-02T00:00:00",
                                                           "fields": "temp_out_c"})).json()["rows"]
                return len(rows) == n

            await wait_for(lambda: n_rows(6))

            async with c.stream("GET", "/api/stream") as r:
                first = await asyncio.wait_for(r.aiter_lines().__anext__(), 3)
                assert first == "event: observation"

            # the station drops the link while 6 more records are written: no gap, no duplicate
            for i in range(6, 12):
                fs.add_record(start + timedelta(minutes=5 * i))
            await fs.disconnect_clients()

            async def n12():
                return await n_rows(12)

            await wait_for(n12, timeout=8)
            assert (await c.get("/api/health")).json()["last_archive_ts"] is not None

        server.should_exit = True
        await asyncio.wait_for(task, 5)
