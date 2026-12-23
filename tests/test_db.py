# SPDX-License-Identifier: 0BSD
import pytest

from vantage_connect.db import Database
from vantage_connect.schema import ARCHIVE_COLUMNS


def row(ts, **kw):
    r = {c: None for c in ARCHIVE_COLUMNS}
    r.update(ts=ts, interval_min=5)
    r.update(kw)
    return r


@pytest.fixture
async def db(tmp_path):
    d = Database()
    await d.open(str(tmp_path / "t.db"))
    yield d
    await d.close()


async def test_insert_is_idempotent(db):
    rows = [row(1000), row(1300), row(1600)]
    assert await db.insert_archive(rows) == 3
    assert await db.insert_archive(rows) == 0


async def test_latest_ts_empty_is_none(db):
    assert await db.latest_ts() is None


async def test_latest_ts(db):
    await db.insert_archive([row(1000), row(1300)])
    assert await db.latest_ts() == 1300


async def test_wal_enabled(db):
    assert await db.journal_mode() == "wal"


async def test_query_raw_sorted(db):
    await db.insert_archive([row(1300, temp_out_c=2.0), row(1000, temp_out_c=1.0)])
    out = await db.query_archive(0, 2000, ["temp_out_c"], None)
    assert [r["ts"] for r in out] == [1000, 1300]
    assert out[0]["temp_out_c"] == 1.0


async def test_query_hourly_aggregation(db):
    await db.insert_archive([
        row(3600, temp_out_c=10.0, rain_mm=1.0, wind_gust_ms=3.0, wind_dir_deg=350),
        row(3900, temp_out_c=20.0, rain_mm=2.0, wind_gust_ms=7.0, wind_dir_deg=10),
        row(7200, temp_out_c=30.0, rain_mm=0.5, wind_gust_ms=1.0, wind_dir_deg=90),
    ])
    out = await db.query_archive(
        3600, 7300, ["temp_out_c", "rain_mm", "wind_gust_ms", "wind_dir_deg"], 3600
    )
    assert [r["ts"] for r in out] == [3600, 7200]
    assert out[0]["temp_out_c"] == pytest.approx(15.0)
    assert out[0]["rain_mm"] == pytest.approx(3.0)
    assert out[0]["wind_gust_ms"] == 7.0
    assert out[0]["wind_dir_deg"] == pytest.approx(0.0, abs=0.5) or out[0][
        "wind_dir_deg"
    ] == pytest.approx(360.0, abs=0.5)


async def test_unknown_field_rejected(db):
    with pytest.raises(ValueError):
        await db.query_archive(0, 10, ["nope"], None)


async def test_et_column_exists_and_is_added_to_an_old_database(tmp_path):
    import sqlite3
    path = str(tmp_path / "old.db")
    old = [c for c in ARCHIVE_COLUMNS if c != "et_mm"]
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE archive (ts INTEGER PRIMARY KEY, interval_min INTEGER NOT NULL, "
                + ", ".join(f"{c} FLOAT" for c in old[2:]) + ")")
    con.execute("INSERT INTO archive (ts, interval_min, temp_out_c) VALUES (1000, 5, 12.5)")
    con.commit()
    con.close()
    d = Database()
    await d.open(path)
    before = await d.query_archive(0, 2000, ["temp_out_c", "et_mm"], None)
    assert before == [{"ts": 1000, "temp_out_c": 12.5, "et_mm": None}]
    await d.insert_archive([row(1300, et_mm=0.5)])
    after = await d.query_archive(1300, 1300, ["et_mm"], None)
    await d.close()
    assert after[0]["et_mm"] == 0.5
    assert "et_mm" in ARCHIVE_COLUMNS
