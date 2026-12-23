# SPDX-License-Identifier: 0BSD
"""SQLite (WAL) storage for the archive: inserts, range queries, aggregates.
"""
import math
from collections import defaultdict

from sqlalchemy import event, select, text
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from .schema import ARCHIVE_COLUMNS, archive, metadata

_SUM = {"rain_mm"}
_MAX = {"wind_gust_ms", "rain_rate_mmh"}
_VECTOR = {"wind_dir_deg"}


def _check_fields(fields: list[str]) -> None:
    for f in fields:
        if f not in ARCHIVE_COLUMNS or f == "ts":
            raise ValueError(f"unknown field: {f}")


class Database:
    """Async SQLite access to the archive table."""
    engine: AsyncEngine

    async def open(self, path: str) -> None:
        """Open the database (WAL mode), create the table and add any missing columns."""
        self.engine = create_async_engine(f"sqlite+aiosqlite:///{path}")

        @event.listens_for(self.engine.sync_engine, "connect")
        def _pragmas(dbapi_conn, _record):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA busy_timeout=5000")
            cur.close()

        async with self.engine.begin() as conn:
            await conn.run_sync(metadata.create_all)
            have = {r[1] for r in await conn.execute(text("PRAGMA table_info(archive)"))}
            for col in ARCHIVE_COLUMNS:  # databases created by an older version
                if col not in have:
                    await conn.execute(text(f"ALTER TABLE archive ADD COLUMN {col} FLOAT"))

    async def close(self) -> None:
        """Dispose of the connection pool."""
        await self.engine.dispose()

    async def journal_mode(self) -> str:
        """Current SQLite journal mode (expected: 'wal')."""
        async with self.engine.connect() as conn:
            return (await conn.execute(text("PRAGMA journal_mode"))).scalar_one()

    async def insert_archive(self, rows: list[dict]) -> int:
        """Insert records, ignoring timestamps already stored; returns the number inserted."""
        if not rows:
            return 0
        stmt = sqlite_insert(archive).on_conflict_do_nothing(index_elements=["ts"])
        async with self.engine.begin() as conn:
            result = await conn.execute(stmt, rows)
            return result.rowcount if result.rowcount >= 0 else 0

    async def existing_ts(self, ts_values: list[int]) -> set[int]:
        """Subset of `ts_values` that already exist in the archive."""
        found: set[int] = set()
        async with self.engine.connect() as conn:
            for i in range(0, len(ts_values), 500):
                chunk = ts_values[i:i + 500]
                res = await conn.execute(select(archive.c.ts).where(archive.c.ts.in_(chunk)))
                found.update(r[0] for r in res)
        return found

    async def latest_ts(self) -> int | None:
        """Timestamp of the newest record, or None when empty."""
        async with self.engine.connect() as conn:
            return (await conn.execute(select(text("MAX(ts)")).select_from(archive))).scalar_one()

    async def agg(self, field: str, start: float, end: float, fn: str) -> float | None:
        """SUM/AVG/MAX/MIN of `field` over records with start < ts <= end (None if no value)."""
        _check_fields([field])
        if fn not in ("SUM", "AVG", "MAX", "MIN"):
            raise ValueError(f"unknown aggregate: {fn}")
        async with self.engine.connect() as conn:
            res = await conn.execute(
                text(f"SELECT {fn}({field}) FROM archive WHERE ts > :a AND ts <= :b"),
                {"a": start, "b": end})
            return res.scalar_one()

    async def extreme_with_ts(self, field: str, start: float, end: float,
                              fn: str) -> tuple[float | None, int | None]:
        """MAX/MIN of `field` in (start, end] and the first timestamp that has that value."""
        if fn not in ("MAX", "MIN"):
            raise ValueError(f"unknown extreme: {fn}")
        value = await self.agg(field, start, end, fn)
        if value is None:
            return None, None
        async with self.engine.connect() as conn:
            res = await conn.execute(
                text(f"SELECT MIN(ts) FROM archive WHERE ts > :a AND ts <= :b AND {field} = :v"),
                {"a": start, "b": end, "v": value})
            return value, res.scalar_one()

    async def first_value(self, field: str, start: float, end: float) -> float | None:
        """Value of `field` in the earliest record with start < ts <= end."""
        _check_fields([field])
        async with self.engine.connect() as conn:
            res = await conn.execute(
                text(f"SELECT {field} FROM archive WHERE ts > :a AND ts <= :b "
                     "ORDER BY ts LIMIT 1"), {"a": start, "b": end})
            row = res.first()
            return None if row is None else row[0]

    async def wind_counts(self, start: float, end: float, calm: float,
                          bounds: list[float]) -> list[tuple[int | None, int, int]]:
        """(sector, speed class, records) with start < ts <= end; sector None means calm.

        16 sectors, 0 = north; class i holds speeds below `bounds[i]`, the last one the rest.
        Records without a speed, or without a direction while windy, are left out.
        """
        classes = " ".join(f"WHEN wind_speed_ms < {float(b)} THEN {i}" for i, b in enumerate(bounds))
        query = text(
            f"SELECT CASE WHEN wind_speed_ms < {float(calm)} THEN NULL "
            "ELSE CAST((wind_dir_deg + 11.25) / 22.5 AS INTEGER) % 16 END AS sector, "
            f"CASE {classes} ELSE {len(bounds)} END AS speed_class, COUNT(*) "
            "FROM archive WHERE ts > :a AND ts <= :b AND wind_speed_ms IS NOT NULL "
            f"AND (wind_dir_deg IS NOT NULL OR wind_speed_ms < {float(calm)}) "
            "GROUP BY sector, speed_class")
        async with self.engine.connect() as conn:
            return [tuple(r) for r in await conn.execute(query, {"a": start, "b": end})]

    async def windrun_km(self, start: float, end: float) -> float:
        """Wind travelled in (start, end]: sum of speed (km/h) x interval (h)."""
        async with self.engine.connect() as conn:
            res = await conn.execute(
                text("SELECT SUM(wind_speed_ms * interval_min) FROM archive "
                     "WHERE ts > :a AND ts <= :b"), {"a": start, "b": end})
            total = res.scalar_one()
            return 0.0 if total is None else total * 3.6 / 60.0

    async def iter_archive(self, start: int, end: int, fields: list[str], chunk: int = 20000):
        """Yield lists of (ts, *fields) rows with start < ts <= end, ordered by ts."""
        _check_fields(fields)
        cols = ", ".join(["ts", *fields])
        query = text(f"SELECT {cols} FROM archive WHERE ts > :a AND ts <= :b ORDER BY ts")
        async with self.engine.connect() as conn:
            result = await conn.stream(query, {"a": start, "b": end})
            async for part in result.partitions(chunk):
                yield part

    async def page_archive(self, start: int, end: int, fields: list[str], sort: str,
                           descending: bool, offset: int, limit: int) -> tuple[int, int, list]:
        """(total, matching start < ts <= end, one page of rows); NULLs sort last."""
        _check_fields([*fields, *([] if sort == "ts" else [sort])])
        cols = ", ".join(["ts", *fields])
        order = f"{sort} IS NULL, {sort} {'DESC' if descending else 'ASC'}"
        if sort == "ts":
            order = f"ts {'DESC' if descending else 'ASC'}"
        where = "WHERE ts > :a AND ts <= :b"
        params = {"a": start, "b": end}
        async with self.engine.connect() as conn:
            total = (await conn.execute(text("SELECT COUNT(*) FROM archive"))).scalar_one()
            found = (await conn.execute(
                text(f"SELECT COUNT(*) FROM archive {where}"), params)).scalar_one()
            result = await conn.execute(
                text(f"SELECT {cols} FROM archive {where} ORDER BY {order} LIMIT :n OFFSET :o"),
                {**params, "n": limit, "o": offset})
            return total, found, [dict(r._mapping) for r in result]

    async def query_archive(
        self, start: int, end: int, fields: list[str], bucket_s: int | None,
        bucket_offset_s: int = 0,
    ) -> list[dict]:
        """Records in [start, end]; with `bucket_s`, aggregated into fixed-size buckets."""
        _check_fields(fields)
        params = {"start": start, "end": end}
        async with self.engine.connect() as conn:
            if bucket_s is None:
                cols = ", ".join(["ts", *fields])
                res = await conn.execute(
                    text(f"SELECT {cols} FROM archive WHERE ts BETWEEN :start AND :end ORDER BY ts"),
                    params,
                )
                return [dict(r._mapping) for r in res]

            params["b"] = bucket_s
            params["o"] = bucket_offset_s
            exprs = []
            for f in fields:
                if f in _VECTOR:
                    continue
                fn = "SUM" if f in _SUM else "MAX" if f in _MAX else "AVG"
                exprs.append(f"{fn}({f}) AS {f}")
            select_list = ", ".join(["((ts + :o) / :b) * :b - :o AS ts", *exprs])
            res = await conn.execute(
                text(
                    f"SELECT {select_list} FROM archive WHERE ts BETWEEN :start AND :end "
                    "GROUP BY ((ts + :o) / :b) ORDER BY ts"
                ),
                params,
            )
            out = [dict(r._mapping) for r in res]
            for f in fields:
                if f in _VECTOR:
                    await self._add_vector_mean(conn, out, f, params)
            return out

    async def _add_vector_mean(self, conn, out: list[dict], field: str, params: dict) -> None:
        res = await conn.execute(
            text(
                f"SELECT ((ts + :o) / :b) * :b - :o AS bts, {field} FROM archive "
                f"WHERE ts BETWEEN :start AND :end AND {field} IS NOT NULL"
            ),
            params,
        )
        groups: dict[int, list[float]] = defaultdict(list)
        for bts, deg in res:
            groups[bts].append(deg)
        for row in out:
            vals = groups.get(row["ts"])
            if not vals:
                row[field] = None
                continue
            s = sum(math.sin(math.radians(v)) for v in vals) / len(vals)
            c = sum(math.cos(math.radians(v)) for v in vals) / len(vals)
            row[field] = math.degrees(math.atan2(s, c)) % 360
