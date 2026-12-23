# SPDX-License-Identifier: 0BSD
import pytest

from vantage_connect.derived import dew_point_c, heat_index_c, wind_chill_c


def test_dew_point():
    assert dew_point_c(20, 50) == pytest.approx(9.3, abs=0.2)


def test_dew_point_none_inputs():
    assert dew_point_c(None, 50) is None
    assert dew_point_c(20, None) is None
    assert dew_point_c(20, 0) is None


def test_wind_chill():
    # Environment Canada formula: -5 C at 10 m/s (36 km/h) -> about -13.7 C
    assert wind_chill_c(-5, 10) == pytest.approx(-13.7, abs=0.3)


def test_wind_chill_not_applicable():
    assert wind_chill_c(15, 10) is None  # too warm
    assert wind_chill_c(-5, 0.5) is None  # too calm
    assert wind_chill_c(None, 5) is None
    assert wind_chill_c(-5, None) is None


def test_heat_index():
    assert heat_index_c(32, 70) == pytest.approx(40.5, abs=1.0)


def test_heat_index_not_applicable():
    assert heat_index_c(20, 70) is None
    assert heat_index_c(None, 70) is None
    assert heat_index_c(32, None) is None
