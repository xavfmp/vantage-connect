# SPDX-License-Identifier: 0BSD
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from vantage_connect.astro import max_solar_rad, sun_position, sun_times

LAT, LON = 45.0, 3.0  # an arbitrary mid-latitude site
PARIS = ZoneInfo("Europe/Paris")


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc).timestamp()


@pytest.mark.parametrize("hour, expected", [(10, 234.77), (12, 455.66), (13, 481.15), (16, 204.64)])
def test_max_solar_rad_matches_the_weewx_reference_values(hour, expected):
    # reference values published with WeeWX's solar_rad_RS (lat 42, lon -72, sea level)
    ts = hour * 3600 + 1422936471
    assert max_solar_rad(ts, 42.0, -72.0, 0.0) == pytest.approx(expected, abs=1.0)


def test_max_solar_rad_is_zero_at_night():
    assert max_solar_rad(utc(2026, 12, 22, 0, 0, 0), LAT, LON, 0.0) == 0.0


def test_sun_position_ranges():
    el, dist = sun_position(utc(2026, 6, 21, 11, 45, 0), LAT, LON)
    assert 67 < el < 69  # solar noon near the June solstice at 45 N: ~68.4 deg
    assert 0.98 < dist < 1.02
    el_night, _ = sun_position(utc(2026, 12, 22, 0, 0, 0), LAT, LON)
    assert el_night < -10


def test_sun_times_in_december():
    midnight = datetime(2026, 12, 22, tzinfo=PARIS).timestamp()
    rise, sset = sun_times(int(midnight), LAT, LON)
    rise_l = datetime.fromtimestamp(rise, PARIS)
    set_l = datetime.fromtimestamp(sset, PARIS)
    assert datetime(2026, 12, 22, 8, 5, tzinfo=PARIS) < rise_l < datetime(
        2026, 12, 22, 8, 30, tzinfo=PARIS)
    assert datetime(2026, 12, 22, 16, 50, tzinfo=PARIS) < set_l < datetime(
        2026, 12, 22, 17, 15, tzinfo=PARIS)


def test_sun_times_polar_day_has_no_sunrise():
    midnight = datetime(2026, 6, 21, tzinfo=timezone.utc).timestamp()
    assert sun_times(int(midnight), 80.0, 10.0) == (None, None)


def test_sun_times_polar_night_has_no_sunrise():
    midnight = datetime(2026, 12, 21, tzinfo=timezone.utc).timestamp()
    assert sun_times(int(midnight), 80.0, 10.0) == (None, None)
