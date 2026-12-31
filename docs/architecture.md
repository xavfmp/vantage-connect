# Architecture

One Python 3.12 process (FastAPI + asyncio), plus the [web interface](webgui.md) in its own
container. The collector's parts:

```
 station ──TCP 22222── Collector ──► LiveState (latest value + SSE fan-out) ──► /api/current, /api/stream
                           │
                           ├──► SQLite (WAL) archive table ──► /api/archive*
                           └──► realtime.txt writer (optional)
```

- **Collector** (`collector.py`) is the only component talking to the station (the datalogger allows one
  client). It connects with exponential backoff, reads the archive period, catches up the archive,
  then loops on live readings. Unexpected errors are logged and the session restarts.
- **Davis client** (`davis/client.py`) implements the protocol; `davis/frames.py` decodes packets;
  `davis/crc.py` is the CRC-CCITT.
- **LiveState** (`state.py`) keeps the latest observation and health, and fans out to SSE subscribers.
- **Database** (`db.py`, `schema.py`) is SQLite in WAL mode accessed through SQLAlchemy async.

## Protocol notes

- Wake-up: `\n` answered by `\n\r`. Live data: `LPS 3 n` returns alternating LOOP and LOOP2 packets
  (99 bytes each, CRC-CCITT polynomial 0x1021, initial value 0).
- Archive: `DMPAFT` with a date/time stamp, then a header (page count, first record index) and 267-byte pages
  (1 sequence byte, 5 × 52-byte records, 4 unused, 2 CRC), acknowledged with `0x06`, `NAK 0x21` to retry,
  `ESC` to stop. The catch-up downloads in chunks and reads a live packet in between.
- The console re-sends 2 h before the requested stamp; results are filtered to `ts > last stored`.
- If that request brings nothing new (a console that does not find the stamp dumps its whole memory),
  the collector asks again from the last stored record.
- Archive timestamps are local time without zone. The ambiguous hour at the end of daylight saving is
  resolved with the previous timestamp (timestamps are monotonic).
- The console memory holds about 2560 records; a longer outage loses the oldest records.
- Clock: `GETTIME` / `SETTIME` (6 bytes + CRC).

## Data model

Table `archive`, primary key `ts` (UTC epoch seconds, end of the interval). Columns: `interval_min`,
`temp_out_c`, `temp_in_c`, `hum_out`, `hum_in`, `pressure_hpa`, `wind_speed_ms`, `wind_gust_ms`,
`wind_dir_deg`, `rain_mm`, `rain_rate_mmh`, `uv_index`, `solar_wm2`, `et_mm`. Inserts are idempotent
(`INSERT OR IGNORE`). Columns added by newer versions are added to existing databases at start-up.
Derived values (dew point, heat index, wind chill) are computed when read, never stored.

## Why SQLite

One station, one writer, a few hundred thousand rows over five years: SQLite in WAL mode is simpler to
run and back up than a server database and amply fast. Keep the file on a local disk.

---
License: 0BSD, same as the code (see [LICENSE](../LICENSE)).
