# SPDX-License-Identifier: 0BSD
"""Optional clean-up of an imported archive (SQLite). Dry run unless --apply is given.

Independent fixes, all replacing values by NULL (never deleting rows):

  --rain-valid-from DATE   rain_mm and rain_rate_mmh before DATE (ISO 8601, UTC unless an offset is
                           given): use it when the rain gauge was out of order, so that the API
                           reports "no data" instead of a false "no rain".
  --max-rain-rate MMH      rain_rate_mmh above MMH: electrical glitches of the tipping bucket.
  --hum-invalid FROM TO    hum_out from FROM to TO (inclusive): outdoor humidity sensor failure.
  --wind-dir-invalid FROM TO
                           wind_dir_deg from FROM to TO (inclusive): wind vane failure. Speeds stay.

Example:
  python scripts/clean_history.py /data/vantage.db --rain-valid-from 2024-01-01T00:00 \
      --max-rain-rate 500 --apply
"""
import argparse
import sqlite3
from datetime import datetime, timezone


def parse_utc(value: str) -> int:
    dt = datetime.fromisoformat(value)
    return int((dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).timestamp())


def clean(con: sqlite3.Connection, rain_valid_from: int | None, max_rain_rate: float | None,
          apply: bool, hum_invalid: tuple[int, int] | None = None,
          wind_dir_invalid: tuple[int, int] | None = None) -> dict[str, int]:
    """Return how many rows each fix touches (and perform the fixes when `apply`)."""
    todo = []
    if rain_valid_from is not None:
        todo.append(("rain_before_valid_from",
                     "WHERE ts < :t AND (rain_mm IS NOT NULL OR rain_rate_mmh IS NOT NULL)",
                     "SET rain_mm = NULL, rain_rate_mmh = NULL", {"t": rain_valid_from}))
    if max_rain_rate is not None:
        todo.append(("rain_rate_above_max", "WHERE rain_rate_mmh > :m",
                     "SET rain_rate_mmh = NULL", {"m": max_rain_rate}))
    if hum_invalid is not None:
        todo.append(("humidity_in_fault_period",
                     "WHERE ts BETWEEN :a AND :b AND hum_out IS NOT NULL",
                     "SET hum_out = NULL", {"a": hum_invalid[0], "b": hum_invalid[1]}))
    if wind_dir_invalid is not None:
        todo.append(("wind_direction_in_fault_period",
                     "WHERE ts BETWEEN :a AND :b AND wind_dir_deg IS NOT NULL",
                     "SET wind_dir_deg = NULL",
                     {"a": wind_dir_invalid[0], "b": wind_dir_invalid[1]}))
    report = {}
    with con:
        for name, where, setter, params in todo:
            report[name] = con.execute(f"SELECT COUNT(*) FROM archive {where}", params).fetchone()[0]
            if apply:
                con.execute(f"UPDATE archive {setter} {where}", params)
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("db_path")
    ap.add_argument("--rain-valid-from", type=parse_utc, metavar="DATE")
    ap.add_argument("--max-rain-rate", type=float, metavar="MMH")
    ap.add_argument("--hum-invalid", type=parse_utc, nargs=2, metavar=("FROM", "TO"))
    ap.add_argument("--wind-dir-invalid", type=parse_utc, nargs=2, metavar=("FROM", "TO"))
    ap.add_argument("--apply", action="store_true", help="write the changes (default: dry run)")
    a = ap.parse_args()
    if all(v is None for v in (a.rain_valid_from, a.max_rain_rate, a.hum_invalid,
                               a.wind_dir_invalid)):
        ap.error("give at least one of --rain-valid-from / --max-rain-rate / --hum-invalid / "
                 "--wind-dir-invalid")
    con = sqlite3.connect(a.db_path)
    report = clean(con, a.rain_valid_from, a.max_rain_rate, a.apply,
                   tuple(a.hum_invalid) if a.hum_invalid else None,
                   tuple(a.wind_dir_invalid) if a.wind_dir_invalid else None)
    for name, n in report.items():
        print(f"{name}: {n} rows {'set to NULL' if a.apply else 'would be set to NULL (dry run)'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
