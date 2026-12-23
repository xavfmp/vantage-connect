# SPDX-License-Identifier: 0BSD
"""HTTP API: live observation, SSE stream, archives and health."""
import asyncio
import json
import time
from contextlib import asynccontextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from .collector import Collector
from .config import Settings
from .db import Database
from .derived import dew_point_c, heat_index_c, wind_chill_c
from .schema import ARCHIVE_COLUMNS
from .state import LiveState

DAY = 86400
BUCKETS = {"raw": None, "1h": 3600, "1d": DAY}
MAX_RANGE_S = {"raw": 366 * DAY, "1h": 366 * DAY, "1d": 3660 * DAY}
DATA_FIELDS = [c for c in ARCHIVE_COLUMNS if c not in ("ts", "interval_min")]


def with_derived(obs: dict) -> dict:
    """Return `obs` plus dew point, heat index and wind chill computed from it."""
    return {
        **obs,
        "dew_point_c": dew_point_c(obs.get("temp_out_c"), obs.get("hum_out")),
        "heat_index_c": heat_index_c(obs.get("temp_out_c"), obs.get("hum_out")),
        "wind_chill_c": wind_chill_c(obs.get("temp_out_c"), obs.get("wind_speed_ms")),
    }


def format_sse(payload: dict, event: str = "observation") -> str:
    """Format `payload` as one Server-Sent Events message."""
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


async def observation_stream(state: LiveState):
    """Yield an SSE message for every live observation until the generator is closed."""
    sub = state.subscribe()
    try:
        async for obs in sub:
            yield format_sse({"ts": int(time.time()), "values": with_derived(obs)})
    finally:
        sub.close()


def _parse_time(value: str, tz: ZoneInfo) -> int:
    try:
        if value.lstrip("-").isdigit():
            return int(value)
        dt = datetime.fromisoformat(value)
        return int((dt if dt.tzinfo else dt.replace(tzinfo=tz)).timestamp())
    except ValueError:
        raise HTTPException(400, f"invalid time: {value!r}") from None


def create_app(settings: Settings, db: Database, state: LiveState,
               collector: Collector | None = None, background: list | None = None) -> FastAPI:
    """Build the FastAPI application; when `collector` is given, start it with the app."""
    tz = ZoneInfo(settings.station_tz)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if collector is None:
            yield
            return
        await db.open(settings.db_path)
        tasks = [asyncio.create_task(job()) for job in (collector.run, *(background or []))]
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await db.close()

    app = FastAPI(title="vantage-connect", lifespan=lifespan)
    if settings.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                           allow_methods=["GET"], allow_headers=["*"])

    @app.get("/api/current")
    async def current():
        """Latest live observation with derived values (503 before the first reading)."""
        cur = state.current()
        if cur is None:
            raise HTTPException(503, "no observation received from the station yet")
        obs, age = cur
        return {"ts": int(time.time() - age), "age_s": round(age, 3), "values": with_derived(obs)}

    @app.get("/api/stream")
    async def stream(request: Request):
        """Server-Sent Events stream of live observations."""
        async def gen():
            agen = observation_stream(state)
            try:
                async for chunk in agen:
                    yield chunk
                    if await request.is_disconnected():
                        break
            finally:
                await agen.aclose()

        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache"})

    @app.get("/api/archive")
    async def archive(from_: str | None = Query(None, alias="from"), to: str | None = None,
                      fields: str | None = None, interval: str = "raw"):
        """Archive records between `from` and `to`, optionally aggregated per hour or day."""
        if interval not in BUCKETS:
            raise HTTPException(400, f"interval must be one of {sorted(BUCKETS)}")
        end = _parse_time(to, tz) if to else int(time.time())
        start = _parse_time(from_, tz) if from_ else end - DAY
        if start > end:
            raise HTTPException(400, "'from' must not be after 'to'")
        if end - start > MAX_RANGE_S[interval]:
            raise HTTPException(400, f"range too large for interval={interval}")
        names = ([f for f in fields.split(",") if f and f != "ts"] if fields else DATA_FIELDS)
        offset = int(datetime.fromtimestamp(start, tz).utcoffset().total_seconds()) \
            if interval == "1d" else 0
        try:
            rows = await db.query_archive(start, end, names, BUCKETS[interval], offset)
        except ValueError as e:
            raise HTTPException(400, str(e)) from None
        return {"fields": names, "rows": rows}

    @app.get("/api/archive/latest")
    async def archive_latest():
        """Most recent archive record, all columns (404 when empty)."""
        latest = await db.latest_ts()
        if latest is None:
            raise HTTPException(404, "archive is empty")
        rows = await db.query_archive(latest, latest, [c for c in ARCHIVE_COLUMNS if c != "ts"],
                                      None)
        return rows[0]

    @app.get("/api/health")
    async def health():
        """Collector, clock and database status for monitoring."""
        try:
            last = await db.latest_ts()
            db_ok = True
        except Exception:
            last, db_ok = None, False
        return {**state.health_snapshot(), "db_ok": db_ok, "last_archive_ts": last}

    return app
