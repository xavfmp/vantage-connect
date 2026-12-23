# SPDX-License-Identifier: 0BSD
import asyncio

import pytest

from vantage_connect import cli
from vantage_connect.db import Database
from vantage_connect.importer import import_weewx, weewx_row_to_archive


def us_row(**kw):
    r = dict(dateTime=1_700_000_000, usUnits=1, interval=5, outTemp=68.4, inTemp=70.0,
             outHumidity=55, inHumidity=40, barometer=29.92, windSpeed=10.0, windGust=15.0,
             windDir=270.0, rain=0.1, rainRate=0.2, UV=1.5, radiation=500.0)
    r.update(kw)
    return r


def test_us_row_is_converted():
    out = weewx_row_to_archive(us_row())
    assert out["ts"] == 1_700_000_000 and out["interval_min"] == 5
    assert out["temp_out_c"] == pytest.approx(20.22, abs=0.01)
    assert out["pressure_hpa"] == pytest.approx(1013.2, abs=0.1)
    assert out["wind_speed_ms"] == pytest.approx(4.47, abs=0.01)
    assert out["wind_gust_ms"] == pytest.approx(6.71, abs=0.01)
    assert out["rain_mm"] == pytest.approx(2.54)
    assert out["rain_rate_mmh"] == pytest.approx(5.08)
    assert out["hum_out"] == 55 and out["wind_dir_deg"] == 270.0
    assert out["uv_index"] == 1.5 and out["solar_wm2"] == 500.0


def test_metric_row_is_converted():
    out = weewx_row_to_archive(us_row(usUnits=16, outTemp=20.0, barometer=1013.0,
                                      windSpeed=36.0, windGust=72.0, rain=0.25, rainRate=0.5))
    assert out["temp_out_c"] == 20.0
    assert out["pressure_hpa"] == 1013.0
    assert out["wind_speed_ms"] == pytest.approx(10.0)
    assert out["wind_gust_ms"] == pytest.approx(20.0)
    assert out["rain_mm"] == pytest.approx(2.5)
    assert out["rain_rate_mmh"] == pytest.approx(5.0)


def test_metricwx_row_is_unchanged():
    out = weewx_row_to_archive(us_row(usUnits=17, outTemp=20.0, barometer=1013.0,
                                      windSpeed=4.0, windGust=8.0, rain=2.5, rainRate=1.0))
    assert (out["temp_out_c"], out["pressure_hpa"], out["wind_speed_ms"], out["rain_mm"]) == (
        20.0, 1013.0, 4.0, 2.5)


def test_et_is_converted_to_mm_per_unit_system():
    assert weewx_row_to_archive(us_row(usUnits=1, ET=0.01))["et_mm"] == pytest.approx(0.254)
    assert weewx_row_to_archive(us_row(usUnits=16, ET=0.05))["et_mm"] == pytest.approx(0.5)
    assert weewx_row_to_archive(us_row(usUnits=17, ET=0.5))["et_mm"] == pytest.approx(0.5)
    assert weewx_row_to_archive(us_row(ET=None))["et_mm"] is None
    assert weewx_row_to_archive(us_row())["et_mm"] is None


def test_nulls_and_missing_columns_become_none():
    out = weewx_row_to_archive({"dateTime": 1000, "usUnits": 1, "outTemp": None})
    assert out["temp_out_c"] is None
    assert out["wind_speed_ms"] is None and out["rain_mm"] is None
    assert out["interval_min"] == 5  # default when the source has no interval


def test_row_without_datetime_or_unknown_units_is_skipped():
    assert weewx_row_to_archive({"usUnits": 1}) is None
    assert weewx_row_to_archive(us_row(usUnits=99)) is None
    assert weewx_row_to_archive(us_row(dateTime=None)) is None


@pytest.fixture
async def db(tmp_path):
    d = Database()
    await d.open(str(tmp_path / "i.db"))
    yield d
    await d.close()


async def count(db):
    return len(await db.query_archive(0, 2**31, ["temp_out_c"], None))


async def test_import_twice_inserts_nothing_the_second_time(db):
    rows = [us_row(dateTime=1000 + 300 * i) for i in range(10)]
    first = await import_weewx(rows, db)
    second = await import_weewx(rows, db)
    assert (first.read, first.converted, first.inserted, first.skipped) == (10, 10, 10, 0)
    assert second.inserted == 0 and second.converted == 10
    assert (first.first_ts, first.last_ts) == (1000, 1000 + 300 * 9)
    assert await count(db) == 10


async def test_dry_run_writes_nothing_and_reports_the_same(db):
    rows = [us_row(dateTime=1000 + 300 * i) for i in range(5)] + [{"usUnits": 1}]
    dry = await import_weewx(rows, db, dry_run=True)
    assert await count(db) == 0
    real = await import_weewx(rows, db)
    assert dry == real and dry.skipped == 1 and dry.inserted == 5


async def test_mixed_units_are_normalised(db):
    rows = [us_row(dateTime=1000, usUnits=1, outTemp=68.0),
            us_row(dateTime=1300, usUnits=17, outTemp=20.0)]
    await import_weewx(rows, db)
    out = await db.query_archive(0, 2000, ["temp_out_c"], None)
    assert [r["temp_out_c"] for r in out] == [pytest.approx(20.0), 20.0]


def test_cli_import_weewx(tmp_path, monkeypatch):
    path = str(tmp_path / "cli.db")
    monkeypatch.setattr(cli, "iter_weewx_mysql", lambda **kw: iter([us_row()]))
    rc = cli.main(["import-weewx", "--host", "h", "--user", "u", "--password", "p",
                   "--database", "weewx", "--db-path", path])
    assert rc == 0

    async def check():
        d = Database()
        await d.open(path)
        n = await count(d)
        await d.close()
        return n

    assert asyncio.run(check()) == 1
