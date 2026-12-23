# SPDX-License-Identifier: 0BSD
"""Periodic work is aligned on the station's archive boundaries, not on the start-up time."""
import pytest

from vantage_connect.clock import seconds_to_slot
from vantage_connect.collector import Collector
from vantage_connect.config import Settings
from vantage_connect.infoclimat import InfoclimatPublisher

BOUNDARY = 1_798_019_400  # a multiple of 300


@pytest.mark.parametrize("now, expected", [
    (BOUNDARY, 20), (BOUNDARY + 19, 1), (BOUNDARY + 20, 300), (BOUNDARY + 21, 299),
    (BOUNDARY + 200, 120),
])
def test_seconds_to_slot(now, expected):
    assert seconds_to_slot(now, 300, 20) == pytest.approx(expected)


def settings(**kw):
    return Settings(station_host="x", station_tz="Europe/Paris", elevation_m=0, **kw)


def test_archive_is_downloaded_just_after_each_interval_ends():
    c = Collector(settings(), None, None, None)
    c.interval_min = 5
    assert c.catch_up_delay(BOUNDARY + 180) == pytest.approx(140)
    c.interval_min = 10
    assert c.catch_up_delay(BOUNDARY + 180) == pytest.approx(300)  # never longer than the period


def test_static_file_is_published_after_the_download():
    p = InfoclimatPublisher(settings(), None)
    assert p.next_delay(BOUNDARY + 180) == pytest.approx(180)  # at boundary + 60 s
