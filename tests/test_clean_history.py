# SPDX-License-Identifier: 0BSD
import importlib.util
import sqlite3
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "clean_history", Path(__file__).parent.parent / "scripts" / "clean_history.py")
ch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ch)


def make_db():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE archive (ts INTEGER PRIMARY KEY, rain_mm FLOAT, rain_rate_mmh FLOAT,"
                " temp_out_c FLOAT)")
    con.executemany("INSERT INTO archive VALUES (?,?,?,?)", [
        (100, 0.0, 0.0, 10.0), (200, 0.0, None, 11.0),   # before the gauge worked
        (300, 0.2, 1.0, 12.0), (400, 0.0, 1872.0, 13.0), (500, 1.0, 20.0, 14.0)])
    return con


def test_dry_run_reports_without_writing():
    con = make_db()
    rep = ch.clean(con, rain_valid_from=300, max_rain_rate=500, apply=False)
    assert rep == {"rain_before_valid_from": 2, "rain_rate_above_max": 1}
    assert con.execute("SELECT COUNT(*) FROM archive WHERE rain_mm IS NULL").fetchone()[0] == 0


def test_apply_nulls_rain_only_and_keeps_every_row():
    con = make_db()
    ch.clean(con, rain_valid_from=300, max_rain_rate=500, apply=True)
    rows = con.execute("SELECT ts, rain_mm, rain_rate_mmh, temp_out_c FROM archive ORDER BY ts").fetchall()
    assert rows == [(100, None, None, 10.0), (200, None, None, 11.0), (300, 0.2, 1.0, 12.0),
                    (400, 0.0, None, 13.0), (500, 1.0, 20.0, 14.0)]


def test_parse_utc_assumes_utc_without_offset():
    assert ch.parse_utc("2024-01-01T00:00") == 1704067200
    assert ch.parse_utc("2024-01-01T02:00+02:00") == 1704067200


def test_humidity_fault_period_is_nulled_and_nothing_else():
    con = make_db()
    con.execute("ALTER TABLE archive ADD COLUMN hum_out INTEGER")
    con.execute("UPDATE archive SET hum_out = 1")
    rep = ch.clean(con, None, None, apply=True, hum_invalid=(200, 400))
    assert rep == {"humidity_in_fault_period": 3}
    rows = con.execute("SELECT ts, hum_out, temp_out_c FROM archive ORDER BY ts").fetchall()
    assert [r[1] for r in rows] == [1, None, None, None, 1]
    assert [r[2] for r in rows] == [10.0, 11.0, 12.0, 13.0, 14.0]


def test_wind_direction_fault_period_keeps_speed():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE archive (ts INTEGER PRIMARY KEY, wind_dir_deg REAL, "
                "wind_speed_ms REAL)")
    con.executemany("INSERT INTO archive VALUES (?, ?, ?)",
                    [(100, 90.0, 1.0), (200, 0.0, 2.0), (300, 45.0, 3.0), (400, 180.0, 4.0)])
    report = ch.clean(con, None, None, apply=True, wind_dir_invalid=(200, 300))
    assert report == {"wind_direction_in_fault_period": 2}
    assert con.execute("SELECT wind_dir_deg, wind_speed_ms FROM archive ORDER BY ts").fetchall() \
        == [(90.0, 1.0), (None, 2.0), (None, 3.0), (180.0, 4.0)]
