# SPDX-License-Identifier: 0BSD
"""Archive table definition. Units are SI-like and fixed: degC, hPa, m/s, mm, W/m2.

`ts` is a UTC epoch (seconds) marking the END of the archive interval, as stored by the console.
Columns: temp_out_c/temp_in_c (degC), hum_out/hum_in (%), pressure_hpa (sea-level), wind_speed_ms
(average), wind_gust_ms (max), wind_dir_deg (prevailing), rain_mm (per interval), rain_rate_mmh
(max), uv_index, solar_wm2 (average), et_mm (evapotranspiration).
"""
from sqlalchemy import Column, Float, Integer, MetaData, Table

metadata = MetaData()

ARCHIVE_COLUMNS: tuple[str, ...] = (
    "ts",
    "interval_min",
    "temp_out_c",
    "temp_in_c",
    "hum_out",
    "hum_in",
    "pressure_hpa",
    "wind_speed_ms",
    "wind_gust_ms",
    "wind_dir_deg",
    "rain_mm",
    "rain_rate_mmh",
    "uv_index",
    "solar_wm2",
    "et_mm",
)

archive = Table(
    "archive",
    metadata,
    Column("ts", Integer, primary_key=True, autoincrement=False),
    Column("interval_min", Integer, nullable=False),
    *[Column(c, Float, nullable=True) for c in ARCHIVE_COLUMNS[2:]],
)

assert tuple(c.name for c in archive.columns) == ARCHIVE_COLUMNS
