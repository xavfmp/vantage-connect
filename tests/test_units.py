# SPDX-License-Identifier: 0BSD
import pytest

from vantage_connect import units


def test_f_to_c():
    assert units.f_to_c(32) == 0


def test_inhg_to_hpa():
    assert units.inhg_to_hpa(29.92) == pytest.approx(1013.2, abs=0.1)


def test_mph_to_ms():
    assert units.mph_to_ms(10) == pytest.approx(4.4704)


def test_in_to_mm():
    assert units.in_to_mm(0.1) == pytest.approx(2.54)


def test_clicks_to_mm():
    assert units.clicks_to_mm(5, 0.2) == pytest.approx(1.0)
    assert units.clicks_to_mm(5, 0.254) == pytest.approx(1.27)
