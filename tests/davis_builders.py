# SPDX-License-Identifier: 0BSD
"""Helpers building raw Davis frames (LOOP, LOOP2, archive pages) for tests and the fake station.

Offsets follow the Vantage Pro2 Serial Communication Reference Manual.
"""
import struct
from datetime import datetime

from vantage_connect.davis.crc import crc16_ccitt

DASH16 = 0x7FFF


def with_crc(body: bytes) -> bytes:
    return body + struct.pack(">H", crc16_ccitt(body))


def _loop_base(packet_type: int) -> bytearray:
    b = bytearray(97)
    b[0:3] = b"LOO"
    b[3] = 0
    b[4] = packet_type
    b[95:97] = b"\n\r"
    return b


def _i16(b: bytearray, off: int, v: int) -> None:
    struct.pack_into("<H", b, off, v & 0xFFFF)


def build_loop(
    temp_out_f=68.4, temp_in_f=70.0, hum_out=55, hum_in=40, baro_inhg=29.92,
    wind_mph=10, wind_avg10_mph=8, wind_dir=270, rain_rate_clicks=0,
    uv_tenths=15, solar=500, day_rain_clicks=0,
) -> bytes:
    b = _loop_base(0)
    _i16(b, 5, 0)
    _i16(b, 7, int(round(baro_inhg * 1000)) if baro_inhg is not None else 0)
    _i16(b, 9, DASH16 if temp_in_f is None else int(round(temp_in_f * 10)))
    b[11] = 255 if hum_in is None else hum_in
    _i16(b, 12, DASH16 if temp_out_f is None else int(round(temp_out_f * 10)))
    b[14] = 255 if wind_mph is None else wind_mph
    b[15] = 255 if wind_avg10_mph is None else wind_avg10_mph
    _i16(b, 16, 0 if wind_dir is None else wind_dir)
    b[33] = 255 if hum_out is None else hum_out
    _i16(b, 41, 0xFFFF if rain_rate_clicks is None else rain_rate_clicks)
    b[43] = 255 if uv_tenths is None else uv_tenths
    _i16(b, 44, DASH16 if solar is None else solar)
    _i16(b, 50, day_rain_clicks)
    return with_crc(bytes(b))


def _s16(b: bytearray, off: int, v: int | None) -> None:
    struct.pack_into("<h", b, off, 255 if v is None else v)


def build_loop2(wind_gust_mph=15.0, wind_avg10_mph=8.5, dew_f=43, heat_f=47, chill_f=38,
                **kw) -> bytes:
    base = build_loop(**kw)
    b = bytearray(base[:97])
    b[3] = 0
    b[4] = 1
    _s16(b, 30, dew_f)
    _s16(b, 35, heat_f)
    _s16(b, 37, chill_f)
    _i16(b, 18, int(round(wind_avg10_mph * 10)))
    _i16(b, 22, DASH16 if wind_gust_mph is None else int(round(wind_gust_mph)))  # whole mph
    return with_crc(bytes(b))


def davis_date(dt: datetime) -> int:
    return dt.day + dt.month * 32 + (dt.year - 2000) * 512


def davis_time(dt: datetime) -> int:
    return dt.hour * 100 + dt.minute


def build_archive_record(
    local_dt: datetime | None, temp_out_f=68.0, hum_out=55, baro_inhg=29.92,
    rain_clicks=0, rain_rate_clicks=0, solar=400, temp_in_f=70.0, hum_in=40,
    wind_avg_mph=5, wind_hi_mph=12, prevailing_dir=12, uv_tenths=10, et_thousandths_in=0,
) -> bytes:
    r = bytearray(b"\xff" * 52)
    if local_dt is None:
        return bytes(r)
    struct.pack_into("<HH", r, 0, davis_date(local_dt), davis_time(local_dt))
    struct.pack_into("<H", r, 4, DASH16 if temp_out_f is None else int(round(temp_out_f * 10)))
    struct.pack_into("<H", r, 10, rain_clicks)
    struct.pack_into("<H", r, 12, rain_rate_clicks)
    struct.pack_into("<H", r, 14, 0 if baro_inhg is None else int(round(baro_inhg * 1000)))
    struct.pack_into("<H", r, 16, DASH16 if solar is None else solar)
    struct.pack_into("<H", r, 20, DASH16 if temp_in_f is None else int(round(temp_in_f * 10)))
    r[22] = 255 if hum_in is None else hum_in
    r[23] = 255 if hum_out is None else hum_out
    r[24] = 255 if wind_avg_mph is None else wind_avg_mph
    r[25] = 255 if wind_hi_mph is None else wind_hi_mph
    r[27] = 255 if prevailing_dir is None else prevailing_dir
    r[28] = 255 if uv_tenths is None else uv_tenths
    r[29] = 255 if et_thousandths_in is None else et_thousandths_in
    r[42] = 0  # Rev B record
    return bytes(r)


def build_page(seq: int, records: list[bytes]) -> bytes:
    """One 267-byte DMP page: seq + 5 records + 4 unused + CRC."""
    recs = list(records) + [build_archive_record(None)] * (5 - len(records))
    return with_crc(bytes([seq]) + b"".join(recs) + b"\xff" * 4)
