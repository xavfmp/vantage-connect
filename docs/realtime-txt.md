# realtime.txt

When `REALTIME_TXT_ENABLED=true`, vantage-connect rewrites a Cumulus-style `realtime.txt` after every
live reading. The format and the computed values follow the WeeWX **Cumulus RealTime** extension
(`user.crt`, v0.23), so sites that consume that file keep working. The code is an independent
reimplementation; no WeeWX code is included.

## Setup

1. Set `STATION_LATITUDE`, `STATION_LONGITUDE` and `ELEVATION_M` (use the same altitude as your WeeWX
   configuration to get identical cloud base and radiation values).
2. Mount the **directory** that should receive the file (not the file: it is replaced atomically by
   a rename, which fails on a single-file bind mount) in `docker-compose.yml`.
3. Set `REALTIME_TXT_ENABLED=true` and `REALTIME_TXT_PATH=/realtime/realtime.txt`.

The file is only written once the archive catch-up is finished. A write error is logged (at most once a
minute) and never interrupts collection.

## Format

58 space-separated fields, units fixed to km/h, °C, mb, mm, m. Missing values are written as
`REALTIME_TXT_NONE` (`NULL`). Date is `dd/mm/yy`, time is station-local.

| # | Field | # | Field |
|---|---|---|---|
| 1-2 | date, time | 30 | min temperature time |
| 3 | outside temperature | 31-32 | max wind speed today (avg) and time |
| 4 | outside humidity | 33-34 | max gust today and time |
| 5 | dew point (console) | 35-36 | max pressure and time |
| 6 | average wind speed, last 10 min | 37-38 | min pressure and time |
| 7 | wind speed | 39 | version string |
| 8 | wind direction (0 → 360) | 40 | always `0` |
| 9 | rain rate | 41 | max gust, last 10 min |
| 10 | rain today | 42 | heat index (console) |
| 11 | pressure | 43 | humidex |
| 12 | wind direction as compass point | 44 | UV index |
| 13 | Beaufort number | 45 | evapotranspiration today (see below) |
| 14-17 | units: wind, temperature, pressure, rain | 46 | solar radiation |
| 18 | wind run today (km) | 47 | average wind bearing, last 10 min |
| 19 | pressure trend (3 h) | 48 | rain, last hour |
| 20-22 | rain this month, this year, yesterday | 49 | forecast code (always `0`) |
| 23-24 | inside temperature, humidity | 50 | is daylight (`1`/`0`) |
| 25 | wind chill (console) | 51 | lost sensor contact (always `0`) |
| 26 | temperature trend (3 h) | 52 | compass point of field 47 |
| 27-28 | max temperature today and time | 53-54 | cloud base and unit (`m`) |
| 29 | min temperature today | 55 | apparent temperature |
| | | 56 | hours since sunrise (as in `user.crt`; not real sunshine) |
| | | 57 | theoretical maximum solar radiation (Ryan-Stolzenbach, transmission 0.8) |
| | | 58 | is sunny (radiation > 0.75 × field 57) |

Notes:

- Daily extremes, rain totals, trends and 10-minute values come from the archive records
  (5-minute resolution), not from the live readings — exactly like `user.crt`.
- Fields 5, 25 and 42 use the console's whole-degree-Fahrenheit values (converted to °C); when the
  console reports none, they are computed (Magnus dew point, NWS wind chill, Rothfusz heat index).
- Field 45 reproduces `user.crt`, which sums the raw ET column of a metric WeeWX database (centimetres)
  but labels it mm: the value written is `sum(et_mm) / 10`.
- Sunrise/sunset and solar position come from a built-in low-precision astronomical model; field 57
  may differ from pyephem by about 0.1 W/m².

## Verifying against a real WeeWX file

```bash
python scripts/compare_realtime.py /data/vantage.db "<one line of your WeeWX realtime.txt>" \
    --lat LAT --lon LON --alt ALTITUDE_M
```

The script rebuilds the line at the same instant from the imported archive and prints the fields
side by side. The database must cover the same period as the reference line.

---
License: 0BSD, same as the code (see [LICENSE](../LICENSE)).
