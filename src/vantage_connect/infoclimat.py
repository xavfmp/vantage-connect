# SPDX-License-Identifier: 0BSD
"""Publication to the Infoclimat "StatIC" network (https://www.infoclimat.fr/stations/static.php).

Builds the `key=value` text file from the archive and uploads it by FTP as `static.txt`.
Units: degC, hPa, km/h, mm, mm/h. All dates and times are UTC, as the field names require.
"""
import asyncio
import io
import logging
import math
import time
from collections.abc import Callable
from datetime import datetime, timezone
from ftplib import FTP
from zoneinfo import ZoneInfo

from .clock import seconds_to_slot
from .config import Settings
from .db import Database
from .derived import dew_point_c
from .realtime import write_atomic
from .schema import ARCHIVE_COLUMNS

log = logging.getLogger(__name__)

VERSION = "vantage-connect-0.1"
MAX_AGE_S = 1200  # do not upload data older than 20 minutes
AFTER_BOUNDARY_S = 60  # publish once the newest archive record has been downloaded


def _num(value: float | None, places: int = 1) -> str:
    if value is None:
        return ""
    text = f"{value:.{places}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def _utc(ts: int | None, fmt: str = "%Hh%M") -> str:
    return "" if ts is None else datetime.fromtimestamp(ts, timezone.utc).strftime(fmt)


def _kmh(value: float | None) -> float | None:
    return None if value is None else value * 3.6


def _mean_direction(degrees: list[float]) -> float | None:
    if not degrees:
        return None
    s = sum(math.sin(math.radians(d)) for d in degrees)
    c = sum(math.cos(math.radians(d)) for d in degrees)
    return round(math.degrees(math.atan2(s, c)), 1) % 360  # 359.99... is north, not 360


async def build_static_text(db: Database, settings: Settings) -> str | None:
    """The StatIC file for the newest archive record, or None when the archive is empty."""
    stop = await db.latest_ts()
    if stop is None:
        return None
    last = (await db.query_archive(stop, stop, [c for c in ARCHIVE_COLUMNS if c != "ts"], None))[0]
    tz = ZoneInfo(settings.station_tz)
    local = datetime.fromtimestamp(stop, tz)
    # A record stamped midnight belongs to the previous day, hence the (start, stop] windows.
    midnight = int(datetime(local.year, local.month, local.day, tzinfo=tz).timestamp())
    new_year = int(datetime(local.year, 1, 1, tzinfo=tz).timestamp())

    wind = _kmh(await db.agg("wind_speed_ms", stop - 600, stop, "AVG"))
    recent = await db.query_archive(stop - 599, stop, ["wind_dir_deg"], None)
    direction = _mean_direction([r["wind_dir_deg"] for r in recent if r["wind_dir_deg"] is not None])
    rate_max, rate_ts = await db.extreme_with_ts("rain_rate_mmh", midnight, stop, "MAX")
    t_min, t_min_ts = await db.extreme_with_ts("temp_out_c", midnight, stop, "MIN")
    t_max, t_max_ts = await db.extreme_with_ts("temp_out_c", midnight, stop, "MAX")

    lines = [
        "# INFORMATIONS",
        f"id_station={settings.static_station_id}",
        "type=txt",
        f"version={VERSION}",
        f"date_releve={_utc(stop, '%d/%m/%Y')}",
        f"heure_releve_utc={_utc(stop)}",
        "# PARAMETRES TEMPS REEL",
        f"temperature={_num(last['temp_out_c'])}",
        f"pression={_num(last['pressure_hpa'])}",
        f"humidite={_num(last['hum_out'])}",
        f"point_de_rosee={_num(dew_point_c(last['temp_out_c'], last['hum_out']))}",
        f"vent_dir_moy={_num(direction if wind else None)}",  # empty when there is no wind
        f"vent_moyen={_num(wind)}",
        f"vent_rafales={_num(_kmh(await db.agg('wind_gust_ms', stop - 600, stop, 'MAX')))}",
        f"pluie_intensite={_num(last['rain_rate_mmh'])}",
        "pluie_intensite_maxi_1h="
        + _num(await db.agg("rain_rate_mmh", stop - 3600, stop, "MAX")),
        "# PARAMETRES TEMPS PASSE",
        f"pluie_cumul_1h={_num(await db.agg('rain_mm', stop - 3600, stop, 'SUM'))}",
        f"pluie_cumul={_num(await db.agg('rain_mm', midnight, stop, 'SUM'))}",
        f"pluie_cumul_heure_utc={_utc(stop)}",
        f"pluie_cumul_annee={_num(await db.agg('rain_mm', new_year, stop, 'SUM'))}",
        f"pluie_intensite_maxi={_num(rate_max)}",
        f"pluie_intensite_maxi_heure_utc={_utc(rate_ts)}",
        f"tn_heure_utc={_utc(t_min_ts)}",
        f"tn_deg_c={_num(t_min)}",
        f"tx_heure_utc={_utc(t_max_ts)}",
        f"tx_deg_c={_num(t_max)}",
        "# ENSOLEILLEMENT",
        f"radiations_solaires_wlk={_num(last['solar_wm2'], 0)}",
        f"uv_wlk={_num(last['uv_index'])}",
    ]
    return "\n".join(lines) + "\n"


class InfoclimatPublisher:
    """Periodically write the StatIC file and upload it; errors are logged, never raised."""

    def __init__(self, settings: Settings, db: Database, ftp_factory=FTP,
                 clock: Callable[[], float] = time.time):
        self.settings, self.db = settings, db
        self.ftp_factory, self.clock = ftp_factory, clock

    async def publish(self) -> None:
        s = self.settings
        try:
            text = await build_static_text(self.db, s)
            if text is None:
                return
            await asyncio.to_thread(write_atomic, s.static_path, text.rstrip("\n"))
            age = self.clock() - (await self.db.latest_ts())
            if not s.static_ftp_user:
                return
            if age >= MAX_AGE_S:
                log.warning("StatIC not uploaded: the newest record is %d s old", age)
                return
            await asyncio.to_thread(self._upload, text)
        except Exception as e:  # publishing must never disturb the collection
            log.error("StatIC publication failed: %s", e)

    def _upload(self, text: str) -> None:
        s = self.settings
        ftp = self.ftp_factory(s.static_ftp_server, timeout=30)
        try:
            ftp.login(s.static_ftp_user, s.static_ftp_password.get_secret_value())
            ftp.storlines("STOR static.txt", io.BytesIO(text.encode("ascii")))
        finally:
            ftp.quit()

    def next_delay(self, now: float) -> float:
        """Wait before the next publication, aligned on the interval boundaries."""
        return seconds_to_slot(now, self.settings.static_interval_s, AFTER_BOUNDARY_S)

    async def run(self) -> None:
        """Publish every `static_interval_s` seconds until cancelled."""
        while True:
            await asyncio.sleep(self.next_delay(self.clock()))
            await self.publish()
