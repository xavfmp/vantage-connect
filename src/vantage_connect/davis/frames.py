# SPDX-License-Identifier: 0BSD
"""Decoders for Davis Vantage LOOP/LOOP2 packets and DMP archive pages.

Offsets follow the Vantage Pro2 Serial Communication Reference Manual.
All values are converted to the project's units (°C, hPa, m/s, mm).
"""
import struct
from datetime import datetime
from zoneinfo import ZoneInfo

from .. import units
from .crc import crc16_ccitt

LOOP_LEN = 99
RECORD_LEN = 52
PAGE_LEN = 267  # 1 seq + 5 * 52 records + 4 unused + 2 CRC
DASH16 = 0x7FFF


class FrameError(Exception):
    """Invalid, corrupted or unexpected frame."""


def _u16(raw: bytes, off: int) -> int:
    return struct.unpack_from("<H", raw, off)[0]


def _temp_c(raw16: int) -> float | None:
    return None if raw16 == DASH16 else units.f_to_c(raw16 / 10.0)


def _byte(raw: bytes, off: int) -> int | None:
    return None if raw[off] == 255 else raw[off]


def _console_temp_c(raw: bytes, off: int) -> float | None:
    """Console-computed temperature: signed whole °F, 255 means dash."""
    (v,) = struct.unpack_from("<h", raw, off)
    return None if v == 255 else units.f_to_c(v)


def _mph_ms(mph: float | None) -> float | None:
    return None if mph is None else units.mph_to_ms(mph)


def _check_loop(raw: bytes, packet_type: int) -> None:
    if len(raw) != LOOP_LEN:
        raise FrameError(f"LOOP frame must be {LOOP_LEN} bytes, got {len(raw)}")
    if raw[0:3] != b"LOO":
        raise FrameError("bad LOOP header")
    if crc16_ccitt(raw) != 0:
        raise FrameError("LOOP CRC mismatch")
    if raw[4] != packet_type:
        raise FrameError(f"expected packet type {packet_type}, got {raw[4]}")


def _loop_common(raw: bytes, rain_click_mm: float) -> dict:
    baro = _u16(raw, 7)
    wdir = _u16(raw, 16)
    rate = _u16(raw, 41)
    solar = _u16(raw, 44)
    uv = _byte(raw, 43)
    return {
        "temp_out_c": _temp_c(_u16(raw, 12)),
        "temp_in_c": _temp_c(_u16(raw, 9)),
        "hum_out": _byte(raw, 33),
        "hum_in": _byte(raw, 11),
        "pressure_hpa": None if baro == 0 else units.inhg_to_hpa(baro / 1000.0),
        "wind_speed_ms": _mph_ms(_byte(raw, 14)),
        "wind_dir_deg": None if wdir == 0 else float(wdir % 360),
        "rain_rate_mmh": None if rate == 0xFFFF else units.clicks_to_mm(rate, rain_click_mm),
        "rain_day_mm": units.clicks_to_mm(_u16(raw, 50), rain_click_mm),
        "uv_index": None if uv is None else uv / 10.0,
        "solar_wm2": None if solar == DASH16 else solar,
    }


def parse_loop(raw: bytes, rain_click_mm: float) -> dict:
    """Decode a 99-byte LOOP packet into a dict of SI values (CRC checked)."""
    _check_loop(raw, 0)
    out = _loop_common(raw, rain_click_mm)
    out["wind_avg_10min_ms"] = _mph_ms(_byte(raw, 15))
    return out


def parse_loop2(raw: bytes, rain_click_mm: float) -> dict:
    """Decode a 99-byte LOOP2 packet: 10-minute wind, gust and console-computed temperatures."""
    _check_loop(raw, 1)
    out = _loop_common(raw, rain_click_mm)
    avg10, gust = _u16(raw, 18), _u16(raw, 22)
    out["wind_avg_10min_ms"] = None if avg10 == DASH16 else units.mph_to_ms(avg10 / 10.0)
    # unlike the 10-minute average (tenths), the 10-minute gust is in whole mph
    out["wind_gust_ms"] = None if gust in (DASH16, 255) else units.mph_to_ms(gust)
    out["console_dew_point_c"] = _console_temp_c(raw, 30)
    out["console_heat_index_c"] = _console_temp_c(raw, 35)
    out["console_wind_chill_c"] = _console_temp_c(raw, 37)
    return out


def _local_to_ts(naive: datetime, tz: ZoneInfo, prev_ts: int) -> int:
    ts0 = int(naive.replace(tzinfo=tz, fold=0).timestamp())
    ts1 = int(naive.replace(tzinfo=tz, fold=1).timestamp())
    if ts1 > ts0:  # ambiguous local time (autumn): second pass if first one already seen
        return ts0 if ts0 > prev_ts else ts1
    return ts0  # normal time, or non-existent spring time (ts1 < ts0)


def _parse_record(rec: bytes, tz: ZoneInfo, rain_click_mm: float, interval_min: int,
                  prev_ts: int) -> dict | None:
    date, time_ = struct.unpack_from("<HH", rec, 0)
    if date == 0xFFFF:
        return None
    try:
        naive = datetime(2000 + (date >> 9), (date >> 5) & 0xF, date & 0x1F,
                         time_ // 100, time_ % 100)
    except ValueError:
        return None
    ts = _local_to_ts(naive, tz, prev_ts)
    baro, solar = _u16(rec, 14), _u16(rec, 16)
    rain_rate, rain = _u16(rec, 12), _u16(rec, 10)
    pdir, uv, et = rec[27], _byte(rec, 28), _byte(rec, 29)
    return {
        "ts": ts,
        "interval_min": interval_min,
        "temp_out_c": _temp_c(_u16(rec, 4)),
        "temp_in_c": _temp_c(_u16(rec, 20)),
        "hum_out": _byte(rec, 23),
        "hum_in": _byte(rec, 22),
        "pressure_hpa": None if baro == 0 else units.inhg_to_hpa(baro / 1000.0),
        "wind_speed_ms": _mph_ms(_byte(rec, 24)),
        "wind_gust_ms": _mph_ms(_byte(rec, 25)),
        "wind_dir_deg": None if pdir == 255 else pdir * 22.5,
        "rain_mm": None if rain == 0xFFFF else units.clicks_to_mm(rain, rain_click_mm),
        "rain_rate_mmh": None if rain_rate == 0xFFFF else units.clicks_to_mm(rain_rate, rain_click_mm),
        "uv_index": None if uv is None else uv / 10.0,
        "solar_wm2": None if solar == DASH16 else solar,
        "et_mm": None if et is None else units.in_to_mm(et / 1000.0),
    }


def parse_archive_page(raw: bytes, tz: ZoneInfo, rain_click_mm: float, interval_min: int,
                       prev_ts: int, start_index: int = 0) -> list[dict]:
    """Decode one 267-byte DMP page into archive rows with ts > prev_ts.

    `prev_ts` also drives the resolution of ambiguous autumn local times.
    `start_index` skips the first records of the page (DMPAFT's first-record index).
    """
    if len(raw) != PAGE_LEN:
        raise FrameError(f"archive page must be {PAGE_LEN} bytes, got {len(raw)}")
    if crc16_ccitt(raw) != 0:
        raise FrameError("archive page CRC mismatch")
    rows: list[dict] = []
    for i in range(start_index, 5):
        rec = raw[1 + i * RECORD_LEN: 1 + (i + 1) * RECORD_LEN]
        row = _parse_record(rec, tz, rain_click_mm, interval_min, prev_ts)
        if row is not None and row["ts"] > prev_ts:
            rows.append(row)
            prev_ts = row["ts"]
    return rows
