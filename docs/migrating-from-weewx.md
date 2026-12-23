# Migrating from WeeWX

vantage-connect stores its own schema; it does not read the WeeWX database at run time. Migration is
a one-time import followed by a cut-over.

## 1. Import the history

The importer reads the WeeWX `archive` table from MySQL/MariaDB (read-only) and writes the SQLite
database. Back up both databases first.

```bash
docker compose run --rm app vantage-connect import-weewx \
    --host DB_HOST --user USER --database weewx --dry-run      # nothing is written
docker compose run --rm app vantage-connect import-weewx \
    --host DB_HOST --user USER --database weewx
```

Options: `--port` (3306), `--table` (`archive`), `--db-path`, `--password` (or `WEEWX_DB_PASSWORD`).
It prints `read / converted / inserted / skipped` counts and the first and last timestamp. Re-running is
safe: existing timestamps are kept. Units are converted according to each row's `usUnits`
(1 = US, 16 = METRIC with km/h, cm and mbar, 17 = METRICWX). Rows with an unknown `usUnits` are
skipped and counted.

### Optional: clean the imported history

The importer copies your data faithfully, including the faults of the old installation. If your rain
gauge was out of order for a while, WeeWX may have stored zeros: the API would then report "no rain"
instead of "no data". `scripts/clean_history.py` replaces values by NULL (rows are never deleted):

```bash
python scripts/clean_history.py /data/vantage.db \
    --rain-valid-from 2024-01-01T00:00 --max-rain-rate 500            # dry run: counts only
python scripts/clean_history.py /data/vantage.db \
    --rain-valid-from 2024-01-01T00:00 --max-rain-rate 500 --apply    # write the changes
```

Pick the date from your own data, e.g. the first record with `rain_mm > 0`. `--max-rain-rate` removes
tipping-bucket glitches (a rate with no rain in the same record). Back up the database first.

## 2. Cut over

The datalogger accepts one client, so the two programs cannot run together.

1. Stop WeeWX: `systemctl disable --now weewx`.
2. Start vantage-connect: `docker compose up -d`. It downloads what the console still holds (about 9 days)
   and fills the gap since the last imported record.
3. Compare `/api/current` with the console display.

Roll-back: `docker compose down`, then start WeeWX again (it recovers the gap from the console).

## What is not replaced

Uploads other than those in [uploads.md](uploads.md) and [Infoclimat](infoclimat-static.md)
(StationRegistry, CWOP…) and the WeeWX skins: the [web interface](webgui.md) takes their place. The Cumulus `realtime.txt` is covered, see [realtime-txt.md](realtime-txt.md).

---
License: 0BSD, same as the code (see [LICENSE](../LICENSE)).
