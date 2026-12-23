# SPDX-License-Identifier: 0BSD
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from vantage_connect.config import Settings
from vantage_connect.db import Database
from vantage_connect.realtime import build_realtime_line, write_atomic
from vantage_connect.schema import ARCHIVE_COLUMNS
from vantage_connect.units import f_to_c

PARIS = ZoneInfo("Europe/Paris")
NOW = datetime(2026, 12, 22, 10, 23, 4, tzinfo=PARIS)

# Reference line in the format written by WeeWX `user.crt` 0.23, for a fictitious site.
SAMPLE = ("22/12/26 10:23:04 8.2 85 6.1 33.8 30.6 329 0.0 0.6 1005.6 NNW 4 km/h C mb mm "
          "336.5 3.5 33.8 467.8 2.8 10.7 76 3.3 0.0 9.6 01:30 8.0 08:20 40.2 04:35 51.5 04:35 "
          "1005.6 10:15 996.2 00:05 5.2.0 0 43.5 8.3 8.2 0 0.0 74 326 0.0 0 1 0 NNW 389 m "
          "1.3 2.0 143.5 0").split()


def settings(**kw) -> Settings:
    base = dict(station_host="x", station_tz="Europe/Paris", elevation_m=100,
                station_latitude=45.0, station_longitude=3.0,
                realtime_txt_enabled=True, realtime_txt_path="/tmp/unused")
    base.update(kw)
    return Settings(**base)


def kmh(v):
    return None if v is None else v / 3.6


def at(h, m, day=22, month=12, year=2026):
    return int(datetime(year, month, day, h, m, tzinfo=PARIS).timestamp())


def row(ts, **kw):
    r = {c: None for c in ARCHIVE_COLUMNS}
    r.update(ts=ts, interval_min=5)
    r.update(kw)
    return r


def day_rows():
    def r(h, m, t, p, ws, gust, d, rain=0.0):
        return row(at(h, m), temp_out_c=t, pressure_hpa=p, wind_speed_ms=kmh(ws),
                   wind_gust_ms=kmh(gust), wind_dir_deg=d, rain_mm=rain, et_mm=0.0)
    return [
        r(0, 5, 9.0, 996.2, 10.0, 20.0, 300.0),
        r(1, 30, 9.6, 997.0, 12.0, 25.0, 310.0),
        r(2, 10, 9.3, 997.5, 15.0, 30.0, 305.0, rain=0.6),
        r(4, 35, 8.9, 999.0, 40.2, 51.5, 320.0),
        r(7, 30, 8.2, 1002.1, 20.0, 30.0, 315.0),
        r(8, 20, 8.0, 1003.0, 25.0, 35.0, 318.0),
        r(10, 15, 8.2, 1005.6, 31.6, 40.0, 329.8),
        r(10, 20, 8.2, 1005.5, 36.0, 43.5, 323.0),
        # yesterday 2.8 mm, earlier this month 30.4 mm, earlier this year 434.0 mm
        row(at(14, 0, day=21), rain_mm=1.3), row(at(20, 0, day=21), rain_mm=1.5),
        row(at(12, 0, day=5), rain_mm=30.4),
        row(at(12, 0, day=3, month=3), rain_mm=434.0),
    ]


LIVE = dict(temp_out_c=8.2, temp_in_c=10.7, hum_out=85, hum_in=76, pressure_hpa=1005.6,
            wind_speed_ms=kmh(30.6), wind_dir_deg=329.0, rain_rate_mmh=0.0, uv_index=0.0,
            solar_wm2=74, console_dew_point_c=f_to_c(43), console_heat_index_c=f_to_c(47),
            console_wind_chill_c=f_to_c(38))


@pytest.fixture
async def db(tmp_path):
    d = Database()
    await d.open(str(tmp_path / "t.db"))
    await d.insert_archive(day_rows())
    yield d
    await d.close()


async def test_line_matches_the_reference_cumulus_line(db):
    line = await build_realtime_line(dict(LIVE), NOW, db, settings())
    f = line.split(" ")
    assert len(f) == 58
    expected_windrun = sum(  # km/h * minutes / 60 over today's rows
        v * 5 / 60 for v in (10.0, 12.0, 15.0, 40.2, 20.0, 25.0, 31.6, 36.0))
    for i, (ours, theirs) in enumerate(zip(f, SAMPLE), start=1):
        if i == 18:
            assert float(ours) == pytest.approx(expected_windrun, abs=0.05)
        elif i == 57:  # maximum solar radiation: compared with a small tolerance
            assert float(ours) == pytest.approx(float(theirs), abs=0.5)
        else:
            assert ours == theirs, f"field {i}: ours {ours!r} vs WeeWX {theirs!r}"


async def test_empty_archive_gives_null_placeholders_and_58_fields(tmp_path):
    d = Database()
    await d.open(str(tmp_path / "e.db"))
    line = await build_realtime_line(dict(LIVE), NOW, d, settings(realtime_txt_none="--"))
    await d.close()
    f = line.split(" ")
    assert len(f) == 58
    assert f[5] == "--" and f[9] == "--"      # windSpeed_avg, dayRain: SUM of nothing
    assert f[26] == "--" and f[27] == "--"    # max temperature and its time


async def test_missing_live_values_become_the_none_placeholder(db):
    live = dict(LIVE, temp_out_c=None, hum_out=None, wind_dir_deg=None, solar_wm2=None)
    f = (await build_realtime_line(live, NOW, db, settings())).split(" ")
    assert len(f) == 58
    assert f[2] == "NULL" and f[3] == "NULL" and f[7] == "NULL"
    assert f[11] == "---"  # compass of an unknown direction
    assert f[44 + 1] == "NULL"  # radiation


async def test_calm_wind_is_reported_as_360_like_cumulus(db):
    f = (await build_realtime_line(dict(LIVE, wind_dir_deg=0.0), NOW, db, settings())).split(" ")
    assert f[7] == "360"


async def test_console_values_fall_back_to_software_when_the_console_sends_dashes(db):
    live = dict(LIVE, console_dew_point_c=None, console_heat_index_c=None,
                console_wind_chill_c=None)
    f = (await build_realtime_line(live, NOW, db, settings())).split(" ")
    assert f[4] == "5.8"      # Magnus dew point of 8.2 C / 85 %
    assert f[41] == "8.2"     # heat index below 27 C is the temperature itself
    assert f[24] != "NULL"


def test_write_atomic_replaces_the_file_without_leaving_temporaries(tmp_path):
    target = tmp_path / "realtime.txt"
    target.write_text("old\n")
    write_atomic(str(target), "new line")
    assert target.read_text() == "new line\n"
    assert [p.name for p in tmp_path.iterdir()] == ["realtime.txt"]


def test_settings_require_coordinates_and_path_when_enabled():
    with pytest.raises(ValueError):
        Settings(station_host="x", station_tz="Europe/Paris", elevation_m=5,
                 realtime_txt_enabled=True, realtime_txt_path="/x")
    with pytest.raises(ValueError):
        Settings(station_host="x", station_tz="Europe/Paris", elevation_m=5,
                 station_latitude=1.0, station_longitude=1.0, realtime_txt_enabled=True)
    s = Settings(station_host="x", station_tz="Europe/Paris", elevation_m=5)
    assert s.realtime_txt_enabled is False


async def test_writer_creates_the_file_and_survives_an_unwritable_path(tmp_path, db):
    from vantage_connect.realtime import RealtimeWriter
    target = tmp_path / "out" / "realtime.txt"
    target.parent.mkdir()
    await RealtimeWriter(settings(realtime_txt_path=str(target)), db)(dict(LIVE))
    assert len(target.read_text().split()) == 58
    bad = RealtimeWriter(settings(realtime_txt_path=str(tmp_path / "missing" / "r.txt")), db)
    await bad(dict(LIVE))  # must not raise
