# SPDX-License-Identifier: 0BSD
"""Compare our realtime.txt line with a real one (WeeWX user.crt) field by field.

Usage: compare_realtime.py DB_PATH "LINE" --lat LAT --lon LON --alt ALT [--tz TZ]
The live-only fields (temperature, humidity, wind, pressure, UV, radiation, console dew point /
heat index / wind chill) are taken from the reference line itself, so the comparison checks the
archive-derived and computed fields against the database at the line's timestamp.
Needs a database imported from the same period as the line.
"""
import argparse
import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

from vantage_connect.config import Settings
from vantage_connect.db import Database
from vantage_connect.realtime import build_realtime_line

NAMES = """date time outTemp outHumidity dewpoint windSpeed_avg windSpeed windDir rainRate dayRain
barometer compass beaufort u_wind u_temp u_pres u_rain windrun pressure_trend rain_month rain_year
rain_yesterday inTemp inHumidity windchill temperature_trend tmax tmax_time tmin tmin_time
wind_max wind_max_time gust_max gust_max_time pmax pmax_time pmin pmin_time version zero
gust_10min heatindex humidex UV ET_today radiation avg_bearing_10min rain_hour zambretti
is_daylight lost_contact avg_compass cloudbase u_cloud appTemp sunshine_hours maxSolarRad
is_sunny""".split()


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("db_path")
    ap.add_argument("line")
    ap.add_argument("--lat", type=float, required=True)
    ap.add_argument("--lon", type=float, required=True)
    ap.add_argument("--alt", type=float, required=True)
    ap.add_argument("--tz", default="Europe/Paris")
    a = ap.parse_args()
    ref = a.line.split()
    if len(ref) != 58:
        raise SystemExit(f"the reference line must have 58 fields, got {len(ref)}")
    tz = ZoneInfo(a.tz)
    now = datetime.strptime(f"{ref[0]} {ref[1]}", "%d/%m/%y %H:%M:%S").replace(tzinfo=tz)

    def num(i):
        return None if ref[i] == "NULL" else float(ref[i])

    obs = dict(temp_out_c=num(2), hum_out=num(3), wind_speed_ms=(num(6) or 0) / 3.6,
               wind_dir_deg=None if num(7) is None else num(7) % 360, rain_rate_mmh=num(8),
               pressure_hpa=num(10), temp_in_c=num(22), hum_in=num(23), uv_index=num(43),
               solar_wm2=num(45), console_dew_point_c=num(4), console_heat_index_c=num(41),
               console_wind_chill_c=num(24))
    s = Settings(station_host="-", station_tz=a.tz, elevation_m=a.alt, station_latitude=a.lat,
                 station_longitude=a.lon, realtime_txt_enabled=True, realtime_txt_path="-")
    db = Database()
    await db.open(a.db_path)
    try:
        ours = (await build_realtime_line(obs, now, db, s)).split()
    finally:
        await db.close()
    bad = 0
    for i, (n, theirs, mine) in enumerate(zip(NAMES, ref, ours), start=1):
        flag = "" if theirs == mine else "  <-- differs"
        bad += bool(flag)
        print(f"{i:2d} {n:20s} WeeWX={theirs:>10s}  ours={mine:>10s}{flag}")
    print(f"\n{58 - bad}/58 fields identical")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
