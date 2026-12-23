# SPDX-License-Identifier: 0BSD
"""Uploads to PWSWeather, Weather Underground and Windy (no network: the transport is faked)."""
import logging
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import ValidationError

from tests.test_infoclimat import at, row
from vantage_connect.config import Settings
from vantage_connect.db import Database
from vantage_connect.publish import UploadPublisher, enabled_services

TS = at(16, 5)


def settings(**kw) -> Settings:
    return Settings(station_host="x", station_tz="Europe/Paris", elevation_m=0, **kw)


ALL = dict(pwsweather_enabled=True, pwsweather_station_id="PWS1", pwsweather_password="s3cret&=",
           wunderground_enabled=True, wunderground_station_id="WU1", wunderground_key="wukey",
           windy_enabled=True, windy_station_id="W1", windy_password="windypw")


@pytest.fixture
async def db(tmp_path):
    d = Database()
    await d.open(str(tmp_path / "p.db"))
    await d.insert_archive([
        row(at(23, 0, day=21), rain_mm=50.0),                      # yesterday
        row(at(9, 0), rain_mm=25.4),                               # today, over an hour ago
        row(TS, temp_out_c=10.0, hum_out=50.0, pressure_hpa=1013.25, wind_speed_ms=4.4704,
            wind_gust_ms=8.9408, wind_dir_deg=270.0, rain_mm=2.54, solar_wm2=100.0,
            uv_index=1.5),
    ])
    yield d
    await d.close()


class Web:
    def __init__(self, status=200, body="success"):
        self.status, self.body, self.urls = status, body, []

    def __call__(self, url):
        self.urls.append(url)
        return self.status, self.body


def query(url):
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


def publisher(db, web, age=60, **kw):
    s = settings(**kw)
    return UploadPublisher(s, db, fetch=web, clock=lambda: TS + age)


def test_nothing_is_enabled_by_default():
    assert enabled_services(settings()) == []


@pytest.mark.parametrize("name", ["pwsweather", "wunderground", "windy"])
def test_an_enabled_service_needs_its_credentials(name):
    with pytest.raises(ValidationError, match=name.upper()):
        settings(**{f"{name}_enabled": True})


async def test_pwsweather_and_wunderground_receive_imperial_values(db):
    web = Web()
    await publisher(db, web, **ALL).publish()
    pws, wu = web.urls[0], web.urls[1]
    assert pws.startswith("https://www.pwsweather.com/pwsupdate/pwsupdate.php?")
    assert wu.startswith(
        "https://weatherstation.wunderground.com/weatherstation/updateweatherstation.php?")
    q = query(pws)
    assert q == {
        "ID": "PWS1", "PASSWORD": "s3cret&=", "action": "updateraw",
        "softwaretype": "vantage-connect", "dateutc": "2026-12-22 15:05:00",
        "tempf": "50.0", "humidity": "50", "dewptf": "32.1", "baromin": "29.921",
        "windspeedmph": "10.0", "windgustmph": "20.0", "winddir": "270",
        "rainin": "0.10", "dailyrainin": "1.10", "solarradiation": "100", "UV": "1.5"}
    assert (query(wu)["ID"], query(wu)["PASSWORD"]) == ("WU1", "wukey")


async def test_windy_receives_metric_values(db):
    web = Web()
    await publisher(db, web, **ALL).publish()
    url = web.urls[2]
    assert url.startswith("https://stations.windy.com/api/v2/observation/update?")
    assert query(url) == {
        "id": "W1", "PASSWORD": "windypw", "ts": str(TS), "softwaretype": "vantage-connect",
        "temp": "10.0", "humidity": "50", "dewpoint": "0.0", "mbar": "1013.2",
        "wind": "4.5", "gust": "8.9", "winddir": "270", "precip": "2.54",
        "solarradiation": "100", "uv": "1.5"}


async def test_a_record_is_sent_once_and_old_data_not_at_all(db):
    web = Web()
    p = publisher(db, web, **ALL)
    await p.publish()
    await p.publish()
    assert len(web.urls) == 3
    stale = Web()
    await publisher(db, stale, age=1300, **ALL).publish()
    assert stale.urls == []


@pytest.mark.parametrize("status, body", [(401, ""), (200, "ERROR: bad password")])
async def test_a_refusal_is_logged_without_secrets_and_retried(db, caplog, status, body):
    web = Web(status, body)
    p = publisher(db, web, **ALL)
    with caplog.at_level(logging.DEBUG):
        await p.publish()
        await p.publish()
    assert "PWSWeather upload failed" in caplog.text
    assert "s3cret" not in caplog.text and "wukey" not in caplog.text
    assert len([u for u in web.urls if "pwsweather" in u]) == 2


async def test_one_broken_service_does_not_stop_the_others(db, caplog):
    seen = []

    def fetch(url):
        seen.append(url)
        if "pwsweather" in url:
            raise OSError(f"cannot reach {url}")
        return 200, "success"

    await publisher(db, fetch, **ALL).publish()
    assert len(seen) == 3
    assert "s3cret" not in caplog.text


async def test_windy_duplicate_answer_counts_as_sent(db):
    web = Web(409, "")
    p = publisher(db, web, windy_enabled=True, windy_station_id="W1", windy_password="pw")
    await p.publish()
    await p.publish()
    assert len(web.urls) == 1
