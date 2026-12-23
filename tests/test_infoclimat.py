# SPDX-License-Identifier: 0BSD
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from vantage_connect.config import Settings
from vantage_connect.db import Database
from vantage_connect.infoclimat import InfoclimatPublisher, build_static_text
from vantage_connect.schema import ARCHIVE_COLUMNS

PARIS = ZoneInfo("Europe/Paris")


def at(h, m, day=22, month=12):
    return int(datetime(2026, month, day, h, m, tzinfo=PARIS).timestamp())


def row(ts, **kw):
    r = {c: None for c in ARCHIVE_COLUMNS}
    r.update(ts=ts, interval_min=5)
    r.update(kw)
    return r


def rows():
    return [
        row(at(12, 0, day=3, month=3), rain_mm=300.0),                    # earlier this year
        row(at(0, 0), temp_out_c=-20.0, rain_mm=50.0),                    # belongs to yesterday
        row(at(4, 5), temp_out_c=13.5, rain_mm=11.2, rain_rate_mmh=53.6),
        row(at(14, 25), temp_out_c=17.1, rain_mm=0.0, rain_rate_mmh=0.0),
        row(at(15, 25), temp_out_c=16.0, rain_mm=0.2, rain_rate_mmh=17.2,
            wind_speed_ms=30.0, wind_gust_ms=40.0, wind_dir_deg=90.0),     # outside 10 minutes
        row(at(16, 0), temp_out_c=15.2, rain_mm=0.2, rain_rate_mmh=2.0,
            wind_speed_ms=20.0 / 3.6, wind_gust_ms=30.0 / 3.6, wind_dir_deg=350.0),
        row(at(16, 5), temp_out_c=15.1, hum_out=91, pressure_hpa=988.0, rain_mm=0.0,
            rain_rate_mmh=0.0, solar_wm2=0.0, uv_index=0.0,
            wind_speed_ms=30.0 / 3.6, wind_gust_ms=98.2 / 3.6, wind_dir_deg=10.0),
    ]


def settings(**kw) -> Settings:
    base = dict(station_host="x", station_tz="Europe/Paris", elevation_m=0,
                static_enabled=True, static_station_id="demo", static_path="/tmp/unused")
    base.update(kw)
    return Settings(**base)


@pytest.fixture
async def db(tmp_path):
    d = Database()
    await d.open(str(tmp_path / "t.db"))
    await d.insert_archive(rows())
    yield d
    await d.close()


def parse(text):
    return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)


async def test_values_units_and_utc_times(db):
    v = parse(await build_static_text(db, settings()))
    assert v["id_station"] == "demo" and v["type"] == "txt"
    assert v["date_releve"] == "22/12/2026"
    assert v["heure_releve_utc"] == "15h05" == v["pluie_cumul_heure_utc"]  # 16:05 in Paris
    assert (v["temperature"], v["pression"], v["humidite"]) == ("15.1", "988", "91")
    assert v["point_de_rosee"] == "13.6"
    assert v["vent_moyen"] == "25" and v["vent_rafales"] == "98.2"
    assert float(v["vent_dir_moy"]) == pytest.approx(0.0, abs=0.1)  # vector mean of 350 and 10
    assert v["pluie_intensite"] == "0" and v["pluie_intensite_maxi_1h"] == "17.2"
    assert v["pluie_cumul_1h"] == "0.4" and v["pluie_cumul"] == "11.6"
    assert v["pluie_cumul_annee"] == "361.6"
    assert (v["pluie_intensite_maxi"], v["pluie_intensite_maxi_heure_utc"]) == ("53.6", "03h05")
    assert (v["tn_deg_c"], v["tn_heure_utc"]) == ("13.5", "03h05")
    assert (v["tx_deg_c"], v["tx_heure_utc"]) == ("17.1", "13h25")
    assert v["radiations_solaires_wlk"] == "0" and v["uv_wlk"] == "0"


async def test_missing_values_are_left_empty(tmp_path):
    d = Database()
    await d.open(str(tmp_path / "e.db"))
    await d.insert_archive([row(at(16, 5))])
    v = parse(await build_static_text(d, settings()))
    await d.close()
    for key in ("temperature", "point_de_rosee", "vent_moyen", "vent_dir_moy", "pluie_cumul",
                "tn_deg_c", "tn_heure_utc"):
        assert v[key] == "", key


async def test_empty_archive_gives_nothing(tmp_path):
    d = Database()
    await d.open(str(tmp_path / "e.db"))
    assert await build_static_text(d, settings()) is None
    await d.close()


class FakeFTP:
    sent: list = []

    def __init__(self, host, timeout):
        self.host = host

    def login(self, user, password):
        self.user, self.password = user, password

    def storlines(self, command, fh):
        FakeFTP.sent.append((self.host, self.user, self.password, command, fh.read()))

    def quit(self):
        pass


@pytest.fixture(autouse=True)
def reset_ftp():
    FakeFTP.sent = []


def publisher(db, tmp_path, now, **kw):
    s = settings(static_path=str(tmp_path / "StatIC.txt"), static_ftp_user="me",
                 static_ftp_password="secret", **kw)
    return InfoclimatPublisher(s, db, ftp_factory=FakeFTP, clock=lambda: now)


async def test_publish_writes_the_file_and_uploads_fresh_data(db, tmp_path):
    await publisher(db, tmp_path, at(16, 7)).publish()
    assert "temperature=15.1" in (tmp_path / "StatIC.txt").read_text()
    (host, user, password, command, data), = FakeFTP.sent
    assert (host, user, password, command) == ("ftp.infoclimat.fr", "me", "secret", "STOR static.txt")
    assert b"temperature=15.1" in data


async def test_stale_data_is_written_but_not_uploaded(db, tmp_path):
    await publisher(db, tmp_path, at(16, 30)).publish()
    assert (tmp_path / "StatIC.txt").exists() and FakeFTP.sent == []


async def test_without_ftp_user_nothing_is_uploaded(db, tmp_path):
    p = publisher(db, tmp_path, at(16, 7))
    p.settings.static_ftp_user = ""
    await p.publish()
    assert FakeFTP.sent == []


async def test_ftp_failure_is_logged_not_raised(db, tmp_path, caplog):
    class Broken(FakeFTP):
        def login(self, user, password):
            raise OSError("refused")

    p = publisher(db, tmp_path, at(16, 7))
    p.ftp_factory = Broken
    await p.publish()
    assert "refused" in caplog.text and "secret" not in caplog.text


def test_disabled_by_default_and_requires_id_and_path():
    base = dict(station_host="x", station_tz="Europe/Paris", elevation_m=0)
    assert Settings(**base).static_enabled is False
    with pytest.raises(ValueError):
        Settings(**base, static_enabled=True, static_path="/x")
    with pytest.raises(ValueError):
        Settings(**base, static_enabled=True, static_station_id="demo")


async def test_background_task_starts_with_the_app(tmp_path):
    import asyncio

    from vantage_connect.api import create_app
    from vantage_connect.state import LiveState

    started = asyncio.Event()

    async def job():
        started.set()
        await asyncio.Event().wait()

    class NoCollector:
        async def run(self):
            await asyncio.Event().wait()

    s = settings(db_path=str(tmp_path / "a.db"))
    app = create_app(s, Database(), LiveState(), NoCollector(), background=[job])
    async with app.router.lifespan_context(app):
        await asyncio.wait_for(started.wait(), 2)
