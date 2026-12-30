# vantage-connect

**English** · [Français](README.fr.md)

A lightweight, WeeWX-like collector for the **Davis Vantage Pro2 with the Ethernet datalogger
(WeatherLinkIP)**. It runs under Docker (a collector and an optional web interface) and provides:

- live observations (LOOP/LOOP2) over HTTP and Server-Sent Events;
- the console archive (DMPAFT), stored in SQLite and queried over HTTP;
- automatic clock synchronisation of the console;
- an importer for an existing WeeWX MySQL history;
- a web interface: live conditions, graphs, records, reports, and widgets to embed in other sites;
- optional uploads to PWSWeather, Weather Underground, Windy and Infoclimat;
- an optional Cumulus-style `realtime.txt`, compatible with the WeeWX `user.crt` extension.

It supports one hardware family only (Vantage Pro2 / Vue with a WeatherLinkIP datalogger, TCP port 22222)
and deliberately stays small: no plug-in system, no skins.

> **The datalogger accepts only one TCP client at a time.** Stop WeeWX (or any other software talking
> to the station) before starting vantage-connect, and vice versa.

## Quick start

With the published images (details in [docs/install.md](docs/install.md)):

```bash
mkdir vantage-connect && cd vantage-connect
curl -fLO https://raw.githubusercontent.com/xavfmp/vantage-connect/main/examples/compose.yml
curl -fL -o .env https://raw.githubusercontent.com/xavfmp/vantage-connect/main/.env.example
# edit .env: STATION_HOST, STATION_TZ, ELEVATION_M, RAIN_CLICK_MM
docker compose up -d
curl localhost:8000/api/health
```

From the sources:

```bash
cp .env.example .env        # then edit it
docker compose up -d --build
```

The SQLite database lives in `./data/vantage.db` (use a local disk, not NFS). Keep the host clock
synchronised (NTP): the console clock is set from it.

On the first start the collector downloads the console archive (up to ~2560 records, about 9 days at
5 minutes). The datalogger serves roughly 500 bytes/s, so this takes **a few minutes**. Live data is
available during the download (see `catching_up` in `/api/health`).

## Configuration

Settings are environment variables (or a `.env` file). See [`.env.example`](.env.example).

| Variable | Default | Description |
|---|---|---|
| `STATION_HOST` | required | Datalogger address |
| `STATION_PORT` | `22222` | Datalogger TCP port |
| `STATION_TZ` | required | Time zone of the console clock (IANA name) |
| `ELEVATION_M` | required | Station altitude in metres |
| `DB_PATH` | `/data/vantage.db` | SQLite file |
| `RAIN_CLICK_MM` | `0.2` | Rain collector: `0.2` mm or `0.254` mm (0.01 in) per tip |
| `LOOP_INTERVAL_S` | `2` | Seconds between live readings |
| `CLOCK_SYNC` | `true` | Enable console clock synchronisation |
| `CLOCK_CHECK_INTERVAL` | `14400` | Seconds between clock checks |
| `CLOCK_MAX_DRIFT` | `5` | Drift (s) that triggers a correction |
| `CORS_ORIGINS` | `[]` | JSON list of allowed origins |
| `STATION_LATITUDE`, `STATION_LONGITUDE` | unset | Required for `realtime.txt` |
| `REALTIME_TXT_ENABLED` | `false` | Write `realtime.txt` |
| `REALTIME_TXT_PATH` | unset | Output path inside the container |
| `REALTIME_TXT_NONE` | `NULL` | Text for missing values |
| `REALTIME_TXT_VERSION` | `5.2.0` | Value of field 39 |

Clock synchronisation never runs during an archive catch-up or within 30 s of an archive interval
boundary. A drift larger than one hour is not corrected automatically; it is reported as
`clock_warning` in `/api/health`.

### Corrections

`CALIBRATION=wind*0.80, temp_out_c-0.3` corrects readings as they leave the station: each entry is a
measurement followed by a factor, an offset or both (`pressure_hpa*1.01+0.5`). Measurements: `wind`
(all wind speeds), `wind_speed_ms`, `wind_gust_ms`, `wind_avg_10min_ms`, `temp_out_c`, `temp_in_c`,
`hum_out`, `hum_in`, `pressure_hpa`, `uv_index`, `solar_wm2`. Corrected values are what gets stored
and published; data already in the database is left as is, and the console display is unaffected.
Rain cannot be corrected.

## Web interface

`docker compose up -d` also starts a web interface on port 8080 (`WEB_PORT`): live conditions, the
last 24 hours, graphs by day, week, month or year with a wind rose, records, yearly reports and the archive with CSV export, a day/night button
and [widgets](docs/webgui.md#widgets) to embed in other sites. See [docs/webgui.md](docs/webgui.md).

![Web interface: live conditions and the last 24 hours](docs/screenshots/live.en.webp)

## HTTP API

Interactive documentation is served at `/docs` (OpenAPI). Summary — details in [docs/api.md](docs/api.md):

```bash
curl localhost:8000/api/current          # latest observation + derived values
curl -N localhost:8000/api/stream        # Server-Sent Events, one event per reading
curl 'localhost:8000/api/archive?from=2026-07-01&to=2026-07-02&fields=temp_out_c,rain_mm&interval=1h'
curl localhost:8000/api/archive/latest
curl localhost:8000/api/health
```

All values use fixed units: °C, hPa, m/s, mm, W/m².

## Importing a WeeWX history

```bash
# 1. back up the WeeWX database, 2. dry run, 3. import (WeeWX may keep running: read-only access)
docker compose run --rm app vantage-connect import-weewx --host DB_HOST --user USER --database weewx --dry-run
docker compose run --rm app vantage-connect import-weewx --host DB_HOST --user USER --database weewx
```

The password comes from `--password` or `WEEWX_DB_PASSWORD`. The import is idempotent and converts
units according to `usUnits` (US, METRIC, METRICWX). Full migration guide, including how to switch
from WeeWX: [docs/migrating-from-weewx.md](docs/migrating-from-weewx.md).

## realtime.txt

Optional Cumulus-format file (58 fields) rewritten after every live reading, byte-compatible with
what the WeeWX `user.crt` extension produces. See [docs/realtime-txt.md](docs/realtime-txt.md).

## Uploads

The newest archive record can be sent to PWSWeather, Weather Underground and Windy Stations; see
[docs/uploads.md](docs/uploads.md).

## Infoclimat (StatIC)

Optional publication of a StatIC file by FTP, see [docs/infoclimat-static.md](docs/infoclimat-static.md).

## Documentation

- [docs/install.md](docs/install.md) — installation from the images
- [docs/webgui.md](docs/webgui.md) — web interface and widgets
- [docs/uploads.md](docs/uploads.md) — uploads to weather networks
- [docs/api.md](docs/api.md) — HTTP API reference
- [docs/architecture.md](docs/architecture.md) — design, data model, protocol notes
- [docs/realtime-txt.md](docs/realtime-txt.md) — the `realtime.txt` writer
- [docs/infoclimat-static.md](docs/infoclimat-static.md) — publication to Infoclimat
- [docs/migrating-from-weewx.md](docs/migrating-from-weewx.md) — import and cut-over

## Development

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]' && .venv/bin/pytest
.venv/bin/python -m tests.fake_station --port 22222   # fake datalogger, no station needed
.venv/bin/python scripts/capture.py HOST              # capture real frames (station must be free)
```

Backup: `sqlite3 data/vantage.db "VACUUM INTO 'backup.db'"`.

## Limitations

- Vantage Pro2 / Vue with WeatherLinkIP only. Serial and USB dataloggers are not supported.
- Uploads are limited to PWSWeather, Weather Underground, Windy and Infoclimat.
- No authentication: put a reverse proxy in front before exposing it to the internet.
- `lost_sensor_contact` is not available (it needs the receiver diagnostics); `realtime.txt` reports 0.

## License

[BSD Zero Clause License (0BSD)](LICENSE): use, copy, modify and distribute for any purpose, with or
without fee, **without even an attribution requirement**. The documentation (this README and `docs/`) is
released under the same terms. Every source file carries an `SPDX-License-Identifier: 0BSD` header.

The `realtime.txt` writer reproduces the output format of the WeeWX Cumulus RealTime extension but is an
independent implementation; no WeeWX code is included.
