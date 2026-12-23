# Infoclimat "StatIC" publication

vantage-connect can feed the [StatIC network](https://www.infoclimat.fr/stations/static.php) of the
Infoclimat association: every `STATIC_INTERVAL_S` seconds (aligned on the clock, one minute after
the boundary, so that the newest record is in) it builds a `key=value` text file from the
archive, writes it to `STATIC_PATH` and uploads it by FTP as `static.txt`.

## Setup

```ini
STATIC_ENABLED=true
STATIC_STATION_ID=your-station-id
STATIC_PATH=/data/StatIC.txt
STATIC_FTP_USER=your-ftp-user
STATIC_FTP_PASSWORD=your-ftp-password
```

Leave `STATIC_FTP_USER` empty to generate the file without uploading it (useful to check it first).
Disable the publication on any test or development instance.

## Behaviour

- Reference time is the newest archive record. Data older than 20 minutes is written but not uploaded.
- All dates and times are **UTC**. Units: °C, hPa, km/h, mm, mm/h.
- "Today" and "this year" start at local midnight (`STATION_TZ`).
- 10-minute wind: average speed, highest gust, vector mean of the direction (empty when there is no
  wind). Rain totals over the last hour, today and the year; today's minimum and maximum temperature
  and maximum rain rate with their times.
- A missing value is left empty. A failed upload is logged and retried at the next interval; it never
  disturbs data collection.
- Note: FTP is not encrypted. It is what the StatIC network offers.

---
License: 0BSD, same as the code (see [LICENSE](../LICENSE)).
