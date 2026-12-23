# SPDX-License-Identifier: 0BSD
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest

from vantage_connect.api import create_app
from vantage_connect.config import Settings
from vantage_connect.db import Database
from vantage_connect.schema import ARCHIVE_COLUMNS
from vantage_connect.state import LiveState

PARIS = ZoneInfo("Europe/Paris")


def at(y, mo, d, h=12, m=0):
    return int(datetime(y, mo, d, h, m, tzinfo=PARIS).timestamp())


def row(ts, **kw):
    r = {c: None for c in ARCHIVE_COLUMNS}
    r.update(ts=ts, interval_min=5)
    r.update(kw)
    return r


ROWS = [
    row(at(2025, 7, 1, 14), temp_out_c=30.0, hum_out=50, rain_mm=0.2, wind_dir_deg=350.0),
    row(at(2025, 7, 1, 15), temp_out_c=30.0, hum_out=50, rain_mm=0.4, wind_dir_deg=10.0),
    row(at(2025, 7, 2, 0, 0), temp_out_c=18.0, rain_mm=1.0),   # midnight: belongs to July 1st
    row(at(2025, 7, 2, 0, 5), temp_out_c=17.0),
    row(at(2026, 1, 10, 6), temp_out_c=-4.0, hum_out=90),
    row(at(2026, 3, 29, 12), temp_out_c=12.0),                  # day of the spring DST change
]


@pytest.fixture
async def client(tmp_path):
    db = Database()
    await db.open(str(tmp_path / "t.db"))
    await db.insert_archive(ROWS)
    settings = Settings(station_host="x", station_tz="Europe/Paris", elevation_m=0)
    app = create_app(settings, db, LiveState())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        c.db = db
        yield c
    await db.close()


async def stats(client, **params):
    r = await client.get("/api/stats", params=params)
    assert r.status_code == 200, r.text
    return r.json()


async def test_all_time_records_with_the_first_time_they_occurred(client):
    body = await stats(client, interval="all", fields="temp_out_c")
    (p,) = body["periods"]
    t = p["stats"]["temp_out_c"]
    assert (t["max"], t["max_ts"]) == (30.0, at(2025, 7, 1, 14))  # first of the two
    assert (t["min"], t["min_ts"]) == (-4.0, at(2026, 1, 10, 6))
    assert t["count"] == 6 and t["avg"] == pytest.approx(103 / 6)


async def test_by_year(client):
    body = await stats(client, interval="year", fields="temp_out_c,rain_mm")
    assert [p["date"] for p in body["periods"]] == ["2025-01-01", "2026-01-01"]
    y25 = body["periods"][0]["stats"]
    assert y25["rain_mm"]["sum"] == pytest.approx(1.6)
    assert y25["temp_out_c"]["min"] == 17.0


async def test_by_day_midnight_record_counts_for_the_previous_day(client):
    body = await stats(client, interval="day", fields="temp_out_c,rain_mm",
                       **{"from": "2025-07-01", "to": "2025-07-02T23:00"})
    d1, d2 = body["periods"]
    assert d1["date"] == "2025-07-01" and d1["start"] == at(2025, 7, 1, 0)
    assert d1["stats"]["rain_mm"]["sum"] == pytest.approx(1.6)
    assert d1["stats"]["temp_out_c"]["min"] == 18.0
    assert d2["stats"]["temp_out_c"]["min"] == 17.0
    assert d2["stats"]["rain_mm"] == {"min": None, "min_ts": None, "max": None, "max_ts": None,
                                      "avg": None, "sum": None, "count": 0}


async def test_by_month_across_a_dst_change(client):
    body = await stats(client, interval="month", fields="temp_out_c", **{"from": "2026-01-01"})
    assert [p["date"] for p in body["periods"]] == ["2026-01-01", "2026-03-01"]
    assert body["periods"][1]["start"] == at(2026, 3, 1, 0)


async def test_wind_direction_is_a_vector_mean_and_has_no_extremes(client):
    body = await stats(client, interval="all", fields="wind_dir_deg")
    w = body["periods"][0]["stats"]["wind_dir_deg"]
    assert w["avg"] == pytest.approx(0.0, abs=0.1) and w["count"] == 2
    assert w["min"] is None and w["max"] is None and w["sum"] is None


async def test_bad_parameters(client):
    assert (await client.get("/api/stats", params={"interval": "week"})).status_code == 400
    assert (await client.get("/api/stats", params={"fields": "ts"})).status_code == 400
    assert (await client.get("/api/stats", params={"fields": "nope"})).status_code == 400


async def test_cached_result_is_refreshed_by_a_new_record(client):
    first = await stats(client, interval="all", fields="temp_out_c")
    await client.db.insert_archive([row(at(2026, 6, 1), temp_out_c=40.0)])
    second = await stats(client, interval="all", fields="temp_out_c")
    assert first["periods"][0]["stats"]["temp_out_c"]["max"] == 30.0
    assert second["periods"][0]["stats"]["temp_out_c"]["max"] == 40.0


async def test_archive_has_5_and_30_minute_steps_and_derived_fields(client):
    base = {"from": "2025-07-01", "to": "2025-07-01T23:59"}
    for step in ("5m", "30m"):
        r = await client.get("/api/archive", params={**base, "interval": step,
                                                     "fields": "dew_point_c"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["fields"] == ["dew_point_c"]
        assert set(body["rows"][0]) == {"ts", "dew_point_c"}
        assert body["rows"][0]["dew_point_c"] == pytest.approx(18.4, abs=0.2)  # 30 C, 50 %


async def test_archive_derived_fields_on_raw_records_and_without_humidity(client):
    r = await client.get("/api/archive", params={"from": "2025-07-01", "to": "2025-07-02T00:05",
                                                 "fields": "temp_out_c,dew_point_c,apparent_temp_c"})
    rows = r.json()["rows"]
    assert rows[0]["dew_point_c"] is not None and rows[0]["temp_out_c"] == 30.0
    assert rows[-1]["dew_point_c"] is None  # no humidity on that record


async def test_stats_accept_derived_fields(client):
    body = await stats(client, interval="all", fields="dew_point_c,apparent_temp_c")
    dew = body["periods"][0]["stats"]["dew_point_c"]
    assert dew["count"] == 3  # only the records that have temperature and humidity
    assert dew["max"] == pytest.approx(18.4, abs=0.2) and dew["max_ts"] == at(2025, 7, 1, 14)
    assert body["periods"][0]["stats"]["apparent_temp_c"]["count"] == 0  # no wind recorded


async def records(client, **params):
    r = await client.get("/api/archive/records", params=params)
    assert r.status_code == 200, r.text
    return r.json()


async def test_records_are_paged_newest_first(client):
    body = await records(client, offset=1, limit=2, fields="temp_out_c,dew_point_c")
    assert body["total"] == body["filtered"] == 6
    assert [r["ts"] for r in body["rows"]] == [at(2026, 1, 10, 6), at(2025, 7, 2, 0, 5)]
    assert set(body["rows"][0]) == {"ts", "temp_out_c", "dew_point_c"}


async def test_records_can_be_sorted_and_restricted(client):
    body = await records(client, sort="temp_out_c", dir="asc", limit=1,
                         **{"from": "2025-07-01", "to": "2025-07-02"})
    assert body["total"] == 6 and body["filtered"] == 3
    assert body["rows"][0]["temp_out_c"] == 18.0


async def test_records_reject_bad_parameters(client):
    for bad in ({"sort": "dew_point_c"}, {"sort": "ts; drop"}, {"dir": "up"},
                {"limit": 0}, {"limit": 5000}, {"offset": -1}, {"fields": "nope"}):
        r = await client.get("/api/archive/records", params=bad)
        assert r.status_code in (400, 422), bad
