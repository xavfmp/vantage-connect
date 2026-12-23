# SPDX-License-Identifier: 0BSD
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest

from vantage_connect.api import create_app, format_sse, observation_stream
from vantage_connect.config import Settings
from vantage_connect.db import Database
from vantage_connect.schema import ARCHIVE_COLUMNS
from vantage_connect.state import LiveState

PARIS = ZoneInfo("Europe/Paris")


def ts(y, mo, d, h=0, mi=0):
    return int(datetime(y, mo, d, h, mi, tzinfo=PARIS).timestamp())


def settings(**kw) -> Settings:
    base = dict(station_host="x", station_tz="Europe/Paris", elevation_m=0)
    base.update(kw)
    return Settings(**base)


def row(t, **kw):
    r = {c: None for c in ARCHIVE_COLUMNS}
    r.update(ts=t, interval_min=5)
    r.update(kw)
    return r


@pytest.fixture
async def db(tmp_path):
    d = Database()
    await d.open(str(tmp_path / "a.db"))
    yield d
    await d.close()


@pytest.fixture
def state():
    return LiveState()


def client(app) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")


async def test_current_503_without_frame(db, state):
    async with client(create_app(settings(), db, state)) as c:
        assert (await c.get("/api/current")).status_code == 503


async def test_current_returns_values_and_derived(db, state):
    state.update({"temp_out_c": 20.0, "hum_out": 50, "wind_speed_ms": 3.0})
    async with client(create_app(settings(), db, state)) as c:
        r = await c.get("/api/current")
    body = r.json()
    assert r.status_code == 200
    assert body["values"]["temp_out_c"] == 20.0
    assert body["values"]["dew_point_c"] == pytest.approx(9.3, abs=0.2)
    assert body["values"]["heat_index_c"] is None
    assert body["age_s"] >= 0 and "ts" in body


async def test_latest_404_on_empty_db(db, state):
    async with client(create_app(settings(), db, state)) as c:
        assert (await c.get("/api/archive/latest")).status_code == 404


async def test_latest_and_archive_raw(db, state):
    await db.insert_archive([row(ts(2026, 7, 1, 12), temp_out_c=20.0),
                             row(ts(2026, 7, 1, 12, 5), temp_out_c=21.0)])
    async with client(create_app(settings(), db, state)) as c:
        latest = (await c.get("/api/archive/latest")).json()
        r = await c.get("/api/archive", params={
            "from": "2026-07-01T12:00:00", "to": "2026-07-01T13:00:00", "fields": "temp_out_c"})
    assert latest["temp_out_c"] == 21.0
    body = r.json()
    assert body["fields"] == ["temp_out_c"]
    assert [x["temp_out_c"] for x in body["rows"]] == [20.0, 21.0]


async def test_archive_accepts_epoch_bounds(db, state):
    await db.insert_archive([row(1000, temp_out_c=1.0)])
    async with client(create_app(settings(), db, state)) as c:
        r = await c.get("/api/archive", params={"from": 0, "to": 2000, "fields": "temp_out_c"})
    assert len(r.json()["rows"]) == 1


async def test_archive_hourly_aggregation(db, state):
    await db.insert_archive([row(ts(2026, 7, 1, 12, 0), temp_out_c=10.0),
                             row(ts(2026, 7, 1, 12, 30), temp_out_c=20.0)])
    async with client(create_app(settings(), db, state)) as c:
        r = await c.get("/api/archive", params={
            "from": "2026-07-01T12:00:00", "to": "2026-07-01T13:00:00",
            "fields": "temp_out_c", "interval": "1h"})
    assert r.json()["rows"][0]["temp_out_c"] == pytest.approx(15.0)


async def test_archive_daily_buckets_follow_local_midnight(db, state):
    await db.insert_archive([row(ts(2026, 7, 1, 0, 30), rain_mm=1.0),
                             row(ts(2026, 7, 1, 23, 30), rain_mm=2.0),
                             row(ts(2026, 7, 2, 0, 30), rain_mm=4.0)])
    async with client(create_app(settings(), db, state)) as c:
        r = await c.get("/api/archive", params={
            "from": "2026-07-01T00:00:00", "to": "2026-07-02T23:59:00",
            "fields": "rain_mm", "interval": "1d"})
    rows = r.json()["rows"]
    assert [x["rain_mm"] for x in rows] == [3.0, 4.0]
    assert rows[0]["ts"] == ts(2026, 7, 1)


@pytest.mark.parametrize("params", [
    {"from": "2026-07-02T00:00:00", "to": "2026-07-01T00:00:00"},
    {"from": "2026-07-01T00:00:00", "to": "2026-07-02T00:00:00", "fields": "nope"},
    {"from": "2020-01-01T00:00:00", "to": "2026-07-01T00:00:00"},
    {"from": "garbage", "to": "2026-07-01T00:00:00"},
    {"from": "2026-07-01T00:00:00", "to": "2026-07-02T00:00:00", "interval": "5min"},
])
async def test_archive_bad_requests_are_400(db, state, params):
    async with client(create_app(settings(), db, state)) as c:
        assert (await c.get("/api/archive", params=params)).status_code == 400


async def test_archive_empty_range_is_empty_list(db, state):
    async with client(create_app(settings(), db, state)) as c:
        r = await c.get("/api/archive", params={"from": 0, "to": 100})
    assert r.status_code == 200 and r.json()["rows"] == []


async def test_health(db, state):
    state.health["connected"] = True
    async with client(create_app(settings(), db, state)) as c:
        body = (await c.get("/api/health")).json()
    assert body["connected"] is True and body["db_ok"] is True
    assert body["last_archive_ts"] is None and body["last_frame_age_s"] is None


async def test_cors_header_for_allowed_origin(db, state):
    app = create_app(settings(cors_origins=["https://site.example"]), db, state)
    async with client(app) as c:
        r = await c.get("/api/health", headers={"Origin": "https://site.example"})
        other = await c.get("/api/health", headers={"Origin": "https://evil.example"})
    assert r.headers["access-control-allow-origin"] == "https://site.example"
    assert "access-control-allow-origin" not in other.headers


async def test_sse_stream_yields_observation_events(state):
    import asyncio
    stream = observation_stream(state)
    first = asyncio.create_task(anext(stream))
    await asyncio.sleep(0)  # let the generator subscribe
    state.update({"temp_out_c": 12.5, "hum_out": 40})
    chunk = await asyncio.wait_for(first, 1)
    assert chunk.startswith("event: observation\ndata: ")
    payload = json.loads(chunk.split("data: ", 1)[1])
    assert payload["values"]["temp_out_c"] == 12.5
    assert chunk.endswith("\n\n")
    await stream.aclose()
    assert format_sse({"a": 1}).endswith("\n\n")
