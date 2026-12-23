# SPDX-License-Identifier: 0BSD
import pytest
from pydantic import ValidationError

from vantage_connect.config import get_settings


def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("STATION_HOST", "10.0.0.5")
    monkeypatch.setenv("STATION_TZ", "Europe/Paris")
    monkeypatch.setenv("ELEVATION_M", "120")
    s = get_settings()
    assert s.station_host == "10.0.0.5"
    assert s.station_port == 22222
    assert s.clock_max_drift == 5
    assert s.rain_click_mm == 0.2


def test_settings_requires_host(monkeypatch):
    monkeypatch.delenv("STATION_HOST", raising=False)
    monkeypatch.setenv("STATION_TZ", "Europe/Paris")
    monkeypatch.setenv("ELEVATION_M", "120")
    with pytest.raises(ValidationError):
        get_settings()
