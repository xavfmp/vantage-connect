# SPDX-License-Identifier: 0BSD
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from tests.davis_builders import build_archive_record, build_loop, build_loop2, build_page
from vantage_connect.davis.crc import crc16_ccitt
from vantage_connect.davis.frames import FrameError, parse_archive_page, parse_loop, parse_loop2

PARIS = ZoneInfo("Europe/Paris")
UTC = ZoneInfo("UTC")


def local_ts(y, mo, d, h, mi, fold=0):
    return int(datetime(y, mo, d, h, mi, tzinfo=PARIS, fold=fold).timestamp())


def test_crc_of_frame_plus_crc_is_zero():
    assert crc16_ccitt(build_loop()) == 0


def test_parse_loop_values():
    v = parse_loop(build_loop(), 0.2)
    assert v["temp_out_c"] == pytest.approx(20.22, abs=0.01)
    assert v["pressure_hpa"] == pytest.approx(1013.2, abs=0.1)
    assert v["wind_speed_ms"] == pytest.approx(4.47, abs=0.01)
    assert v["hum_out"] == 55
    assert v["wind_dir_deg"] == 270
    assert v["uv_index"] == pytest.approx(1.5)
    assert v["solar_wm2"] == 500


def test_parse_loop_rain_uses_click_size():
    raw = build_loop(rain_rate_clicks=10, day_rain_clicks=5)
    assert parse_loop(raw, 0.2)["rain_day_mm"] == pytest.approx(1.0)
    assert parse_loop(raw, 0.254)["rain_day_mm"] == pytest.approx(1.27)
    assert parse_loop(raw, 0.2)["rain_rate_mmh"] == pytest.approx(2.0)


def test_parse_loop_dash_values_become_none():
    raw = build_loop(temp_out_f=None, hum_out=None, wind_mph=None, wind_dir=None,
                     uv_tenths=None, solar=None, rain_rate_clicks=None, baro_inhg=None)
    v = parse_loop(raw, 0.2)
    for k in ("temp_out_c", "hum_out", "wind_speed_ms", "wind_dir_deg", "uv_index",
              "solar_wm2", "rain_rate_mmh", "pressure_hpa"):
        assert v[k] is None, k


def test_parse_loop2_gust():
    v = parse_loop2(build_loop2(wind_gust_mph=15.0), 0.2)
    assert v["wind_gust_ms"] == pytest.approx(6.71, abs=0.01)
    assert v["wind_avg_10min_ms"] == pytest.approx(3.80, abs=0.01)


def test_corrupted_frame_rejected():
    raw = bytearray(build_loop())
    raw[14] ^= 0xFF
    with pytest.raises(FrameError):
        parse_loop(bytes(raw), 0.2)


def test_wrong_packet_type_rejected():
    with pytest.raises(FrameError):
        parse_loop(build_loop2(), 0.2)
    with pytest.raises(FrameError):
        parse_loop2(build_loop(), 0.2)


def test_archive_page_skips_empty_records():
    page = build_page(0, [
        build_archive_record(datetime(2026, 7, 1, 12, 0)),
        build_archive_record(datetime(2026, 7, 1, 12, 5), rain_clicks=5, wind_hi_mph=20),
    ])
    recs = parse_archive_page(page, PARIS, 0.2, 5, prev_ts=0)
    assert len(recs) == 2
    assert recs[0]["ts"] == local_ts(2026, 7, 1, 12, 0)
    assert recs[1]["rain_mm"] == pytest.approx(1.0)
    assert recs[1]["wind_gust_ms"] == pytest.approx(8.94, abs=0.01)
    assert recs[1]["interval_min"] == 5
    assert recs[0]["wind_dir_deg"] == pytest.approx(270.0)  # index 12 * 22.5


def test_archive_page_respects_prev_ts_and_start_index():
    page = build_page(0, [
        build_archive_record(datetime(2026, 7, 1, 12, 0)),
        build_archive_record(datetime(2026, 7, 1, 12, 5)),
        build_archive_record(datetime(2026, 7, 1, 12, 10)),
    ])
    first = local_ts(2026, 7, 1, 12, 0)
    assert [r["ts"] for r in parse_archive_page(page, PARIS, 0.2, 5, prev_ts=first)] == [
        local_ts(2026, 7, 1, 12, 5), local_ts(2026, 7, 1, 12, 10)]
    assert len(parse_archive_page(page, PARIS, 0.2, 5, prev_ts=0, start_index=2)) == 1


def test_archive_dash_values_become_none():
    page = build_page(0, [build_archive_record(
        datetime(2026, 7, 1, 12, 0), temp_out_f=None, hum_out=None, solar=None,
        baro_inhg=None, wind_avg_mph=None, prevailing_dir=None, uv_tenths=None)])
    r = parse_archive_page(page, PARIS, 0.2, 5, prev_ts=0)[0]
    for k in ("temp_out_c", "hum_out", "solar_wm2", "pressure_hpa", "wind_speed_ms",
              "wind_dir_deg", "uv_index"):
        assert r[k] is None, k


def test_archive_ambiguous_october_hour_gives_distinct_utc_timestamps():
    page = build_page(0, [
        build_archive_record(datetime(2026, 10, 25, 2, 30)),
        build_archive_record(datetime(2026, 10, 25, 2, 55)),
        build_archive_record(datetime(2026, 10, 25, 2, 30)),  # second pass, after fall back
    ])
    ts = [r["ts"] for r in parse_archive_page(page, PARIS, 0.2, 5, prev_ts=0)]
    assert ts[0] == local_ts(2026, 10, 25, 2, 30, fold=0)
    assert ts[2] == local_ts(2026, 10, 25, 2, 30, fold=1)
    assert ts[2] - ts[0] == 3600
    assert len(set(ts)) == 3


def test_archive_nonexistent_march_time_does_not_raise():
    page = build_page(0, [build_archive_record(datetime(2026, 3, 29, 2, 30))])
    assert len(parse_archive_page(page, PARIS, 0.2, 5, prev_ts=0)) == 1


def test_archive_page_bad_crc_rejected():
    page = bytearray(build_page(0, [build_archive_record(datetime(2026, 7, 1, 12, 0))]))
    page[10] ^= 0x01
    with pytest.raises(FrameError):
        parse_archive_page(bytes(page), PARIS, 0.2, 5, prev_ts=0)


def test_parse_loop2_console_computed_values():
    v = parse_loop2(build_loop2(dew_f=43, heat_f=47, chill_f=38), 0.2)
    assert v["console_dew_point_c"] == pytest.approx(6.11, abs=0.01)
    assert v["console_heat_index_c"] == pytest.approx(8.33, abs=0.01)
    assert v["console_wind_chill_c"] == pytest.approx(3.33, abs=0.01)


def test_parse_loop2_console_values_negative_and_dash():
    v = parse_loop2(build_loop2(dew_f=-5, heat_f=None, chill_f=None), 0.2)
    assert v["console_dew_point_c"] == pytest.approx(-20.56, abs=0.01)
    assert v["console_heat_index_c"] is None
    assert v["console_wind_chill_c"] is None


def test_archive_et_is_decoded_in_mm():
    page = build_page(0, [
        build_archive_record(datetime(2026, 7, 1, 12, 0), et_thousandths_in=12),
        build_archive_record(datetime(2026, 7, 1, 12, 5), et_thousandths_in=None)])
    a, b = parse_archive_page(page, PARIS, 0.2, 5, prev_ts=0)
    assert a["et_mm"] == pytest.approx(0.3048)
    assert b["et_mm"] is None


def test_parse_loop2_gust_is_in_whole_mph():
    # Seen on the real console: raw 11 while the wind was 8 mph. It is 11 mph, not 1.1.
    v = parse_loop2(build_loop2(wind_gust_mph=11.0), 0.2)
    assert v["wind_gust_ms"] == pytest.approx(4.917, abs=0.001)
