# HTTP API

Base URL: `http://HOST:8000`. All endpoints are `GET` and return JSON, except `/api/stream`.
OpenAPI documentation is served at `/docs`. CORS is enabled for the origins listed in `CORS_ORIGINS`.

Units are fixed: temperatures °C, pressure hPa, wind m/s, rain mm, radiation W/m².

## `GET /api/current`

Latest observation (LOOP + LOOP2 merged) with derived values.

```json
{"ts": 1766395384, "age_s": 0.9, "values": {
  "temp_out_c": 8.2, "temp_in_c": 21.3, "hum_out": 85, "hum_in": 40,
  "pressure_hpa": 1005.6, "wind_speed_ms": 8.5, "wind_dir_deg": 329.0,
  "wind_avg_10min_ms": 6.1, "wind_gust_ms": 12.1,
  "rain_rate_mmh": 0.0, "rain_day_mm": 0.6, "uv_index": 0.0, "solar_wm2": 74,
  "console_dew_point_c": 6.1, "console_heat_index_c": 8.3, "console_wind_chill_c": 3.3,
  "dew_point_c": 5.8, "heat_index_c": null, "wind_chill_c": 3.0}}
```

`age_s` is the time since the reading. Missing sensor values are `null`. The `console_*` values are
those computed by the console (whole °F converted to °C); `dew_point_c`, `heat_index_c` and
`wind_chill_c` are computed by vantage-connect. Returns `503` until the first reading arrives.

## `GET /api/stream`

Server-Sent Events: one `observation` event per reading, `data` is `{"ts": ..., "values": {...}}`
(same `values` as `/api/current`). A slow client drops its oldest events; it never slows collection.

```js
new EventSource("/api/stream").addEventListener("observation", e => console.log(JSON.parse(e.data)));
```

## `GET /api/archive`

| Parameter | Default | Description |
|---|---|---|
| `from`, `to` | last 24 h | ISO 8601 (station time zone when no offset is given) or epoch seconds |
| `fields` | all | Comma-separated columns: `temp_out_c, temp_in_c, hum_out, hum_in, pressure_hpa, wind_speed_ms, wind_gust_ms, wind_dir_deg, rain_mm, rain_rate_mmh, uv_index, solar_wm2, et_mm` |
| `interval` | `raw` | `raw` (archive records), `1h`, or `1d` (days aligned on station-local midnight) |

Aggregation: rain is summed, gusts and rain rate take the maximum, wind direction is a vector mean,
everything else is averaged. Limits: 366 days for `raw`/`1h`, 3660 days for `1d` (`400` beyond).

```json
{"fields": ["temp_out_c", "rain_mm"], "rows": [{"ts": 1782900000, "temp_out_c": 17.4, "rain_mm": 0.0}]}
```

`ts` is a UTC epoch; for raw records it marks the end of the archive interval.

## `GET /api/archive/latest`

The most recent archive record with all columns (`404` when the archive is empty).

## `GET /api/health`

```json
{"connected": true, "last_error": null, "catching_up": false, "clock_drift_s": 0.4,
 "last_clock_sync": null, "clock_warning": null, "last_frame_age_s": 1.1,
 "db_ok": true, "last_archive_ts": 1766395200}
```

Use it for container health checks and monitoring.

---
License: 0BSD, same as the code (see [LICENSE](../LICENSE)).
