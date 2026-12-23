# SPDX-License-Identifier: 0BSD
"""Import of a WeeWX `archive` table (MySQL) into the vantage-connect archive."""
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from . import units
from .db import Database

BATCH = 5000
US, METRIC, METRICWX = 1, 16, 17


@dataclass
class ImportReport:
    """Counters returned by an import run."""
    read: int = 0
    converted: int = 0
    inserted: int = 0
    skipped: int = 0
    first_ts: int | None = None
    last_ts: int | None = None


def _num(row: dict, key: str, fn=None):
    v = row.get(key)
    if v is None:
        return None
    return fn(v) if fn else v


def weewx_row_to_archive(row: dict) -> dict | None:
    """Map one WeeWX archive row to the project's schema/units; None if unusable."""
    ts, system = row.get("dateTime"), row.get("usUnits")
    if ts is None or system not in (US, METRIC, METRICWX):
        return None
    if system == US:
        temp, press, wind = units.f_to_c, units.inhg_to_hpa, units.mph_to_ms
        rain = units.in_to_mm
    elif system == METRIC:
        temp, press = None, None
        wind = lambda v: v / 3.6  # noqa: E731  km/h -> m/s
        rain = lambda v: v * 10.0  # noqa: E731  cm -> mm
    else:
        temp = press = wind = rain = None
    return {
        "ts": int(ts),
        "interval_min": int(row.get("interval") or 5),
        "temp_out_c": _num(row, "outTemp", temp),
        "temp_in_c": _num(row, "inTemp", temp),
        "hum_out": _num(row, "outHumidity"),
        "hum_in": _num(row, "inHumidity"),
        "pressure_hpa": _num(row, "barometer", press),
        "wind_speed_ms": _num(row, "windSpeed", wind),
        "wind_gust_ms": _num(row, "windGust", wind),
        "wind_dir_deg": _num(row, "windDir"),
        "rain_mm": _num(row, "rain", rain),
        "rain_rate_mmh": _num(row, "rainRate", rain),
        "uv_index": _num(row, "UV"),
        "solar_wm2": _num(row, "radiation"),
        "et_mm": _num(row, "ET", rain),
    }


async def _flush(batch: list[dict], db: Database, dry_run: bool, report: ImportReport) -> None:
    if not batch:
        return
    if dry_run:
        report.inserted += len({r["ts"] for r in batch} - await db.existing_ts([r["ts"] for r in batch]))
    else:
        report.inserted += await db.insert_archive(batch)
    batch.clear()


async def import_weewx(source_rows: Iterable[dict], db: Database, dry_run: bool = False) -> ImportReport:
    """Convert and insert WeeWX archive rows (idempotent); dry-run writes nothing."""
    report, batch = ImportReport(), []
    for row in source_rows:
        report.read += 1
        out = weewx_row_to_archive(row)
        if out is None:
            report.skipped += 1
            continue
        report.converted += 1
        ts = out["ts"]
        report.first_ts = ts if report.first_ts is None else min(report.first_ts, ts)
        report.last_ts = ts if report.last_ts is None else max(report.last_ts, ts)
        batch.append(out)
        if len(batch) >= BATCH:
            await _flush(batch, db, dry_run, report)
    await _flush(batch, db, dry_run, report)
    return report


def iter_weewx_mysql(host: str, user: str, password: str, database: str,
                     table: str = "archive", port: int = 3306) -> Iterator[dict]:
    """Stream the WeeWX archive table in chronological order (read-only, server-side cursor)."""
    import pymysql
    from pymysql.cursors import SSDictCursor

    if not re.fullmatch(r"[A-Za-z0-9_]+", table):
        raise ValueError(f"invalid table name: {table!r}")
    conn = pymysql.connect(host=host, port=port, user=user, password=password,
                           database=database, cursorclass=SSDictCursor)
    try:
        with conn.cursor() as cur:
            cur.execute(f"SELECT * FROM `{table}` ORDER BY dateTime")
            yield from cur
    finally:
        conn.close()
