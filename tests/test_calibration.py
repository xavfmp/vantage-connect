# SPDX-License-Identifier: 0BSD
"""User corrections (CALIBRATION) applied to readings as they arrive."""
import asyncio

import pytest
from pydantic import ValidationError

from tests.test_collector import (collector, connect_for_catchup, env, fill,  # noqa: F401
                                  wait_for)
from vantage_connect.calibration import Calibration
from vantage_connect.config import Settings


def apply(spec, **values):
    return Calibration.parse(spec).apply(values)


def test_factor_offset_and_both():
    out = apply("wind_speed_ms*0.8, temp_out_c-0.3, pressure_hpa*1.01+0.5",
                wind_speed_ms=10.0, temp_out_c=20.0, pressure_hpa=1000.0, hum_out=50.0)
    assert out == pytest.approx({"wind_speed_ms": 8.0, "temp_out_c": 19.7,
                                 "pressure_hpa": 1010.5, "hum_out": 50.0})


def test_wind_alias_covers_every_wind_speed_but_not_direction():
    out = apply("wind*0.5", wind_speed_ms=4.0, wind_gust_ms=8.0, wind_avg_10min_ms=6.0,
                wind_dir_deg=90.0)
    assert out == {"wind_speed_ms": 2.0, "wind_gust_ms": 4.0, "wind_avg_10min_ms": 3.0,
                   "wind_dir_deg": 90.0}


def test_missing_values_stay_missing_and_bounds_apply():
    out = apply("wind-1, hum_out+5, temp_out_c+1",
                wind_speed_ms=0.4, hum_out=98.0, temp_out_c=None)
    assert out == {"wind_speed_ms": 0.0, "hum_out": 100.0, "temp_out_c": None}


def test_console_derived_values_are_dropped_when_their_input_changes():
    obs = {"wind_speed_ms": 5.0, "temp_out_c": 5.0, "console_dew_point_c": 1.0,
           "console_heat_index_c": 5.0, "console_wind_chill_c": 2.0}
    out = Calibration.parse("wind*0.8").apply(obs)
    assert out["console_wind_chill_c"] is None
    assert out["console_dew_point_c"] == 1.0
    assert obs["console_wind_chill_c"] == 2.0  # the input is not modified


def test_empty_setting_changes_nothing():
    assert apply("", temp_out_c=1.0) == {"temp_out_c": 1.0}


@pytest.mark.parametrize("spec", ["wnd*0.8", "wind=0.8", "wind*", "wind", "temp_out_c*a",
                                  "wind_dir_deg+10", "rain_mm*2"])
def test_invalid_setting_stops_the_start_up(spec):
    with pytest.raises(ValidationError, match="CALIBRATION"):
        Settings(station_host="x", station_tz="Europe/Paris", elevation_m=0, calibration=spec)


async def test_archive_and_live_readings_are_stored_corrected(env):  # noqa: F811
    fs, db, state = env
    fill(fs, 6)
    c = collector(fs, db, state)
    c.settings.calibration = "temp_out_c+10"
    c = type(c)(c.settings, db, state, c._client_factory, catchup_interval_s=0.2)
    await connect_for_catchup(c)
    await c.catch_up()
    await c._client.close()
    rows = await db.query_archive(0, 2**31, ["temp_out_c"], None)
    task = asyncio.create_task(c.run())
    await wait_for(lambda: state.current() is not None)
    task.cancel()
    assert state.current()[0]["temp_out_c"] == pytest.approx(30.22, abs=0.01)
    assert rows[0]["temp_out_c"] == pytest.approx(30.22, abs=0.5)
