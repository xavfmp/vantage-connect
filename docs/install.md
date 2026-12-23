# Installation from the published images

You need Docker with the Compose plugin, on a PC (amd64) or a 64-bit Raspberry Pi (arm64), and a
network route to the WeatherLinkIP datalogger. No source code, no build.

> **The datalogger accepts only one TCP client at a time.** Stop WeeWX (or any other software
> talking to the station) first.

## 1. Get the two files

```bash
mkdir vantage-connect && cd vantage-connect
curl -fLO https://raw.githubusercontent.com/xavfmp/vantage-connect/main/examples/compose.yml
curl -fL -o .env https://raw.githubusercontent.com/xavfmp/vantage-connect/main/.env.example
```

## 2. Describe your station

Edit `.env`: at least `STATION_HOST`, `STATION_TZ`, `ELEVATION_M` and `RAIN_CLICK_MM`. Useful for
the web interface: `STATION_NAME`, `WEB_LANGUAGE`, `WEB_UNITS`, `STATION_LATITUDE` and
`STATION_LONGITUDE`. All settings are listed in the [README](../README.md#configuration).

## 3. Start

```bash
docker compose up -d
docker compose logs -f app
```

- Web interface: `http://HOST:8080`
- API: `http://HOST:8000` (documentation at `/docs`, health at `/api/health`)

The first start downloads the console archive (about 9 days), which takes a few minutes; live data
is shown meanwhile. The database is `./data/vantage.db`.

There is no authentication: do not expose these ports to the internet as they are. Put a reverse
proxy in front (see [webgui.md](webgui.md)).

## Updating

```bash
docker compose pull && docker compose up -d
```

To stay on a given version, set `VANTAGE_VERSION=0.1.0` in `.env`. Back up the database first:
copy `data/` while the collector is stopped.

---
License: 0BSD, same as the code (see [LICENSE](../LICENSE)).
