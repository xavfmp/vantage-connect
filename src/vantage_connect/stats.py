# SPDX-License-Identifier: 0BSD
"""Per-day, per-month, per-year and all-time statistics over the archive.

Periods are calendar periods of the station time zone. A record is stamped at the END of its
archive interval, so a period covers (start, next start]: the midnight record belongs to the
previous day.
"""
import math
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .db import Database

INTERVALS = ("day", "month", "year", "all")
_VECTOR = {"wind_dir_deg"}  # circular: only a vector mean is meaningful
_EMPTY = {"min": None, "min_ts": None, "max": None, "max_ts": None,
          "avg": None, "sum": None, "count": 0}


class _Field:
    __slots__ = ("vector", "count", "total", "lo", "lo_ts", "hi", "hi_ts", "sin", "cos")

    def __init__(self, vector: bool):
        self.vector, self.count, self.total = vector, 0, 0.0
        self.lo = self.lo_ts = self.hi = self.hi_ts = None
        self.sin = self.cos = 0.0

    def add(self, ts: int, v: float) -> None:
        self.count += 1
        if self.vector:
            self.sin += math.sin(math.radians(v))
            self.cos += math.cos(math.radians(v))
            return
        self.total += v
        if self.lo is None or v < self.lo:  # strict: keep the first occurrence
            self.lo, self.lo_ts = v, ts
        if self.hi is None or v > self.hi:
            self.hi, self.hi_ts = v, ts

    def result(self) -> dict:
        if not self.count:
            return dict(_EMPTY)
        if self.vector:
            mean = round(math.degrees(math.atan2(self.sin, self.cos)), 6) % 360
            return {**_EMPTY, "avg": mean, "count": self.count}
        return {"min": self.lo, "min_ts": self.lo_ts, "max": self.hi, "max_ts": self.hi_ts,
                "avg": self.total / self.count, "sum": self.total, "count": self.count}


def _bounds(ts: int, interval: str, tz: ZoneInfo) -> tuple[datetime, int]:
    """Start (local) and end (epoch) of the period containing the record stamped `ts`."""
    d = datetime.fromtimestamp(ts - 1, tz)
    if interval == "day":
        start = datetime(d.year, d.month, d.day, tzinfo=tz)
        nxt = (start + timedelta(days=1)).replace(tzinfo=tz)
    elif interval == "month":
        start = datetime(d.year, d.month, 1, tzinfo=tz)
        nxt = datetime(d.year + d.month // 12, d.month % 12 + 1, 1, tzinfo=tz)
    else:
        start = datetime(d.year, 1, 1, tzinfo=tz)
        nxt = datetime(d.year + 1, 1, 1, tzinfo=tz)
    return start, int(nxt.timestamp())


async def compute_stats(db: Database, tz: ZoneInfo, interval: str, fields: list[str],
                        start: int, end: int, derived: dict | None = None) -> list[dict]:
    """Statistics of `fields` for the records with start < ts <= end, one entry per period.

    `derived` maps a computed field name to (stored input columns, function).
    """
    periods: list[dict] = []
    acc: list[_Field] = []
    stop = None  # end of the current period

    def close() -> None:
        if acc:
            periods[-1]["stats"] = {f: a.result() for f, a in zip(fields, acc)}

    derived = derived or {}
    columns = list(dict.fromkeys(
        c for f in fields for c in (derived[f][0] if f in derived else (f,))))
    index = {c: i for i, c in enumerate(columns, start=1)}
    getters = [(derived[f][1], [index[c] for c in derived[f][0]]) if f in derived
               else (None, index[f]) for f in fields]

    async for chunk in db.iter_archive(start, end, columns):  # ordered by ts
        for row in chunk:
            ts = row[0]
            if stop is None or (interval != "all" and ts > stop):
                close()
                if interval == "all":
                    first, stop = datetime.fromtimestamp(ts - 1, tz), ts
                else:
                    first, stop = _bounds(ts, interval, tz)
                periods.append({"start": int(first.timestamp()), "date": first.date().isoformat()})
                acc = [_Field(f in _VECTOR) for f in fields]
            for a, (func, where) in zip(acc, getters):
                value = row[where] if func is None else func(*(row[i] for i in where))
                if value is not None:
                    a.add(ts, value)
    close()
    return periods
