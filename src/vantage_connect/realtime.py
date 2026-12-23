# SPDX-License-Identifier: 0BSD
"""Cumulus-style `realtime.txt` (58 space-separated fields), compatible with WeeWX `user.crt`.

Units are fixed: km/h, °C, mb, mm, m. Daily extremes, rain totals, trends and averages come from
the archive, exactly as the WeeWX extension reads them from its database.
"""
import asyncio
import logging
import math
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from .astro import max_solar_rad, sun_times
from .config import Settings
from .db import Database
from .derived import heat_index_c

log = logging.getLogger(__name__)

COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
           "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW", "N"]
BEAUFORT_KNOTS = (1, 4, 7, 11, 17, 22, 28, 34, 41, 48, 56, 64)
MS_TO_KNOTS = 1.943844492
SUNNY_THRESHOLD = 0.75
METER_PER_FOOT = 0.3048


def _magnus(t: float | None, rh: float | None) -> float | None:
    if t is None or rh is None:
        return None
    try:
        gamma = 17.27 * t / (237.7 + t) + math.log(rh / 100.0)
        return 237.7 * gamma / (17.27 - gamma)
    except (ValueError, OverflowError, ZeroDivisionError):
        return None


def _humidex(t: float | None, rh: float | None) -> float | None:
    dp = _magnus(t, rh)
    if t is None or dp is None:
        return None
    e = 6.11 * math.exp(5417.7530 * (1 / 273.15 - 1 / (dp + 273.15)))
    h = 0.5555 * (e - 10.0)
    return t + h if h > 0 else t


def _apparent_temp(t: float | None, rh: float | None, ws_ms: float | None) -> float | None:
    if t is None or rh is None or not 0 <= rh <= 100 or ws_ms is None or ws_ms < 0:
        return None
    e = (rh / 100.0) * 6.105 * math.exp(17.27 * t / (237.7 + t))
    return t + 0.33 * e - 0.7 * ws_ms - 4.0


def _wind_chill(t: float | None, ws_ms: float | None) -> float | None:
    """NWS wind chill, as WeeWX computes it when the console gives no value."""
    if t is None or ws_ms is None:
        return None
    tf, mph = t * 9 / 5 + 32, ws_ms * 2.236936
    if tf >= 50.0 or mph <= 3.0:
        return t
    wc = 35.74 + 0.6215 * tf + (-35.75 + 0.4275 * tf) * math.pow(mph, 0.16)
    return (wc - 32) * 5 / 9


def _beaufort(ws_ms: float | None) -> int | None:
    if ws_ms is None:
        return None
    knots = abs(ws_ms) * MS_TO_KNOTS
    return sum(knots >= limit for limit in BEAUFORT_KNOTS)


def _compass(deg: float | None) -> str:
    return "---" if deg is None else COMPASS[int((deg + 11.25) / 22.5)]


def _clamp_degrees(deg: float | None) -> float | None:
    return None if deg is None else (360.0 if deg == 0.0 else deg)


def _times(ts: int | None, tz: ZoneInfo) -> str | None:
    return None if ts is None else datetime.fromtimestamp(ts, tz).strftime("%H:%M")


def _kmh(v: float | None) -> float | None:
    return None if v is None else v * 3.6


async def build_realtime_line(obs: dict, now: datetime, db: Database, settings: Settings) -> str:
    """Build the 58-field realtime.txt line for `now` from `obs` and the archive."""
    tz = ZoneInfo(settings.station_tz)
    now = now.astimezone(tz)
    ts = int(now.timestamp())
    midnight = datetime(now.year, now.month, now.day, tzinfo=tz)
    sod = int(midnight.timestamp())
    month_start = int(datetime(now.year, now.month, 1, tzinfo=tz).timestamp())
    year_start = int(datetime(now.year, 1, 1, tzinfo=tz).timestamp())
    lat, lon = settings.station_latitude, settings.station_longitude
    none = settings.realtime_txt_none

    t, rh = obs.get("temp_out_c"), obs.get("hum_out")
    ws, wdir = obs.get("wind_speed_ms"), obs.get("wind_dir_deg")
    baro = obs.get("pressure_hpa")

    def fmt(value, places=None) -> str:
        if value is None:
            return none
        return str(value) if places is None else f"{float(value):.{places}f}"

    dewpoint = obs.get("console_dew_point_c")
    if dewpoint is None:
        dewpoint = _magnus(t, rh)
    heat = obs.get("console_heat_index_c")
    if heat is None:
        heat = heat_index_c(t, rh)
        heat = t if heat is None else heat
    chill = obs.get("console_wind_chill_c")
    if chill is None:
        chill = _wind_chill(t, ws)

    soft_dew = _magnus(t, rh)
    cloudbase = (None if soft_dew is None else
                 settings.elevation_m + (t - soft_dew) * 1000 / 2.5 * METER_PER_FOOT)

    avg_ws = _kmh(await db.agg("wind_speed_ms", ts - 600, ts, "AVG"))
    old_baro = await db.first_value("pressure_hpa", ts - 3 * 3600, ts)
    old_temp = await db.first_value("temp_out_c", ts - 3 * 3600, ts)
    day_rain = await db.agg("rain_mm", sod, ts, "SUM")
    t_max, t_max_ts = await db.extreme_with_ts("temp_out_c", sod, ts, "MAX")
    t_min, t_min_ts = await db.extreme_with_ts("temp_out_c", sod, ts, "MIN")
    ws_max, ws_max_ts = await db.extreme_with_ts("wind_speed_ms", sod, ts, "MAX")
    g_max, g_max_ts = await db.extreme_with_ts("wind_gust_ms", sod, ts, "MAX")
    p_max, p_max_ts = await db.extreme_with_ts("pressure_hpa", sod, ts, "MAX")
    p_min, p_min_ts = await db.extreme_with_ts("pressure_hpa", sod, ts, "MIN")
    gust_10 = _kmh(await db.agg("wind_gust_ms", ts - 600, ts, "MAX"))
    dir_10 = _clamp_degrees(await db.agg("wind_dir_deg", ts - 600, ts, "AVG"))
    et_today = await db.agg("et_mm", sod, ts, "SUM")

    rise, sset = sun_times(sod, lat, lon)
    if rise is None or sset is None:
        is_daylight, sun_hours = 0, 0.0
    else:
        is_daylight = int(rise < ts < sset)
        sun_hours = 0.0 if ts <= rise else (min(ts, sset) - rise) / 3600.0
    radiation = obs.get("solar_wm2")
    max_rad = max_solar_rad(ts, lat, lon, settings.elevation_m)
    sunny = int(bool(radiation) and bool(max_rad) and radiation > SUNNY_THRESHOLD * max_rad)

    fields = [
        now.strftime("%d/%m/%y"), now.strftime("%H:%M:%S"),                           # 1-2
        fmt(t, 1), fmt(rh, 0), fmt(dewpoint, 1), fmt(avg_ws, 1), fmt(_kmh(ws), 1),    # 3-7
        fmt(_clamp_degrees(wdir), 0), fmt(obs.get("rain_rate_mmh"), 1), fmt(day_rain, 1),
        fmt(baro, 1), _compass(wdir), fmt(_beaufort(ws)),                             # 11-13
        "km/h", "C", "mb", "mm",                                                      # 14-17
        fmt(await db.windrun_km(sod, ts), 1),                                         # 18
        fmt(None if baro is None or old_baro is None else baro - old_baro, 1),        # 19
        fmt(await db.agg("rain_mm", month_start, ts, "SUM"), 1),                      # 20
        fmt(await db.agg("rain_mm", year_start, ts, "SUM"), 1),                       # 21
        fmt(await db.agg("rain_mm", sod - 86400, sod, "SUM"), 1),                     # 22
        fmt(obs.get("temp_in_c"), 1), fmt(obs.get("hum_in"), 0), fmt(chill, 1),       # 23-25
        fmt(None if t is None or old_temp is None else t - old_temp, 1),              # 26
        fmt(t_max, 1), fmt(_times(t_max_ts, tz)), fmt(t_min, 1), fmt(_times(t_min_ts, tz)),
        fmt(_kmh(ws_max), 1), fmt(_times(ws_max_ts, tz)),                             # 31-32
        fmt(_kmh(g_max), 1), fmt(_times(g_max_ts, tz)),                               # 33-34
        fmt(p_max, 1), fmt(_times(p_max_ts, tz)), fmt(p_min, 1), fmt(_times(p_min_ts, tz)),
        settings.realtime_txt_version, "0",                                           # 39-40
        fmt(gust_10, 1), fmt(heat, 1), fmt(_humidex(t, rh), 1),                       # 41-43
        fmt(obs.get("uv_index"), 0),                                                  # 44
        fmt(None if et_today is None else et_today / 10.0, 1),                        # 45 (cm)
        fmt(radiation, 0), fmt(dir_10, 0), fmt(await db.agg("rain_mm", ts - 3600, ts, "SUM"), 1),
        "0", str(is_daylight), "0", _compass(dir_10),                                 # 49-52
        fmt(cloudbase, 0), "m", fmt(_apparent_temp(t, rh, ws), 1),                    # 53-55
        fmt(sun_hours, 1), fmt(max_rad, 1), str(sunny),                               # 56-58
    ]
    assert len(fields) == 58
    return " ".join(fields)


def write_atomic(path: str, text: str) -> None:
    """Write `text` + newline so readers never see a partial file (same-directory rename)."""
    directory, name = os.path.split(path)
    tmp = os.path.join(directory, f".{name}.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
    os.replace(tmp, path)


class RealtimeWriter:
    """Collector hook: rewrite the file after each live observation; never raises."""

    def __init__(self, settings: Settings, db: Database):
        self.settings, self.db = settings, db
        self._last_error_log = 0.0

    async def __call__(self, obs: dict) -> None:
        try:
            line = await build_realtime_line(obs, datetime.now(ZoneInfo(self.settings.station_tz)),
                                             self.db, self.settings)
            await asyncio.to_thread(write_atomic, self.settings.realtime_txt_path, line)
        except Exception as e:  # a broken output file must never stop the collection
            if time.monotonic() - self._last_error_log > 60:
                self._last_error_log = time.monotonic()
                log.error("cannot write %s: %s", self.settings.realtime_txt_path, e)
