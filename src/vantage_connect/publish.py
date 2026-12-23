# SPDX-License-Identifier: 0BSD
"""Uploads of the newest archive record to PWSWeather, Weather Underground and Windy.

PWSWeather and Weather Underground share the "updateweatherstation" protocol (US units). Windy
Stations (API v2) accepts the same kind of request with metric values. Every service takes its
credentials in the query string, so request URLs are never logged.
"""
import asyncio
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import datetime, timezone
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from .clock import seconds_to_slot
from .config import Settings
from .db import Database
from .derived import dew_point_c
from .schema import ARCHIVE_COLUMNS

log = logging.getLogger(__name__)

SOFTWARE = "vantage-connect"
MAX_AGE_S = 1200  # never upload data older than 20 minutes
INTERVAL_S = 300  # Windy accepts one update per 5 minutes at most
AFTER_BOUNDARY_S = 60  # publish once the newest archive record has been downloaded


async def latest_reading(db: Database, tz: ZoneInfo) -> dict | None:
    """The newest archive record plus dew point and rain totals, or None when there is none."""
    ts = await db.latest_ts()
    if ts is None:
        return None
    r = (await db.query_archive(ts, ts, [c for c in ARCHIVE_COLUMNS if c != "ts"], None))[0]
    local = datetime.fromtimestamp(ts, tz)
    midnight = int(datetime(local.year, local.month, local.day, tzinfo=tz).timestamp())
    r["ts"] = ts
    r["dew_point_c"] = dew_point_c(r["temp_out_c"], r["hum_out"])
    r["rain_1h_mm"] = await db.agg("rain_mm", ts - 3600, ts, "SUM")
    r["rain_today_mm"] = await db.agg("rain_mm", midnight, ts, "SUM")
    if not r["wind_speed_ms"] and not r["wind_gust_ms"]:
        r["wind_dir_deg"] = None  # no wind, no direction
    return r


def _fill(params: dict, reading: dict, fields) -> dict:
    """Add `(parameter, reading key, converter, format)` entries for the values that exist."""
    for name, key, convert, fmt in fields:
        if reading.get(key) is not None:
            params[name] = format(convert(reading[key]), fmt)
    return params


def _same(v):
    return v


def _fahrenheit(c):
    return c * 9 / 5 + 32


def _mph(ms):
    return ms / 0.44704


def _inches(mm):
    return mm / 25.4


AMBIENT_FIELDS = (
    ("tempf", "temp_out_c", _fahrenheit, ".1f"), ("humidity", "hum_out", _same, ".0f"),
    ("dewptf", "dew_point_c", _fahrenheit, ".1f"),
    ("baromin", "pressure_hpa", lambda v: v / 33.8638866667, ".3f"),
    ("windspeedmph", "wind_speed_ms", _mph, ".1f"), ("windgustmph", "wind_gust_ms", _mph, ".1f"),
    ("winddir", "wind_dir_deg", _same, ".0f"), ("rainin", "rain_1h_mm", _inches, ".2f"),
    ("dailyrainin", "rain_today_mm", _inches, ".2f"),
    ("solarradiation", "solar_wm2", _same, ".0f"), ("UV", "uv_index", _same, ".1f"),
)

WINDY_FIELDS = (
    ("temp", "temp_out_c", _same, ".1f"), ("humidity", "hum_out", _same, ".0f"),
    ("dewpoint", "dew_point_c", _same, ".1f"), ("mbar", "pressure_hpa", _same, ".1f"),
    ("wind", "wind_speed_ms", _same, ".1f"), ("gust", "wind_gust_ms", _same, ".1f"),
    ("winddir", "wind_dir_deg", _same, ".0f"), ("precip", "rain_1h_mm", _same, ".2f"),
    ("solarradiation", "solar_wm2", _same, ".0f"), ("uv", "uv_index", _same, ".1f"),
)


class Ambient:
    """A service speaking the "updateweatherstation" protocol."""

    def __init__(self, name: str, url: str, station_id: str, password: str):
        self.name, self.url = name, url
        self.station_id, self.password = station_id, password

    def request_url(self, reading: dict) -> str:
        when = datetime.fromtimestamp(reading["ts"], timezone.utc)
        params = {"ID": self.station_id, "PASSWORD": self.password, "action": "updateraw",
                  "softwaretype": SOFTWARE, "dateutc": when.strftime("%Y-%m-%d %H:%M:%S")}
        return f"{self.url}?{urlencode(_fill(params, reading, AMBIENT_FIELDS))}"

    def refusal(self, status: int, body: str) -> str | None:
        """Why the upload was not accepted, or None."""
        if status != 200:
            return f"HTTP {status}"
        if body.lstrip().startswith("ERROR") or "invalid" in body.lower():
            return "the service rejected the station id, password or data"
        return None


class Windy:
    name = "Windy"
    url = "https://stations.windy.com/api/v2/observation/update"

    def __init__(self, station_id: str, password: str):
        self.station_id, self.password = station_id, password

    def request_url(self, reading: dict) -> str:
        params = {"id": self.station_id, "PASSWORD": self.password, "ts": str(reading["ts"]),
                  "softwaretype": SOFTWARE}
        return f"{self.url}?{urlencode(_fill(params, reading, WINDY_FIELDS))}"

    def refusal(self, status: int, body: str) -> str | None:
        return None if status in (200, 409) else f"HTTP {status}"  # 409: already received


def enabled_services(s: Settings) -> list:
    services = []
    if s.pwsweather_enabled:
        services.append(Ambient(
            "PWSWeather", "https://www.pwsweather.com/pwsupdate/pwsupdate.php",
            s.pwsweather_station_id, s.pwsweather_password.get_secret_value()))
    if s.wunderground_enabled:
        services.append(Ambient(
            "Weather Underground",
            "https://weatherstation.wunderground.com/weatherstation/updateweatherstation.php",
            s.wunderground_station_id, s.wunderground_key.get_secret_value()))
    if s.windy_enabled:
        services.append(Windy(s.windy_station_id, s.windy_password.get_secret_value()))
    return services


def http_get(url: str) -> tuple[int, str]:
    request = urllib.request.Request(url, headers={"User-Agent": SOFTWARE})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read(2000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


class UploadPublisher:
    """Send each new archive record to the enabled services; errors are logged, never raised."""

    def __init__(self, settings: Settings, db: Database,
                 fetch: Callable[[str], tuple[int, str]] = http_get,
                 clock: Callable[[], float] = time.time):
        self.settings, self.db = settings, db
        self.fetch, self.clock = fetch, clock
        self.services = enabled_services(settings)
        self._sent: dict[str, int] = {}  # service name -> ts of the last accepted record

    async def publish(self) -> None:
        try:
            reading = await latest_reading(self.db, ZoneInfo(self.settings.station_tz))
        except Exception as e:
            log.error("upload: cannot read the archive: %s", e)
            return
        if reading is None or self.clock() - reading["ts"] >= MAX_AGE_S:
            return
        for service in self.services:
            if self._sent.get(service.name) == reading["ts"]:
                continue
            try:
                status, body = await asyncio.to_thread(self.fetch, service.request_url(reading))
                problem = service.refusal(status, body)
            except Exception as e:  # the message may quote the URL: log the type only
                problem = type(e).__name__
            if problem is None:
                self._sent[service.name] = reading["ts"]
                log.debug("%s upload accepted", service.name)
            else:
                log.warning("%s upload failed: %s", service.name, problem)

    async def run(self) -> None:
        """Publish shortly after each 5-minute boundary until cancelled."""
        while True:
            await asyncio.sleep(seconds_to_slot(self.clock(), INTERVAL_S, AFTER_BOUNDARY_S))
            await self.publish()
