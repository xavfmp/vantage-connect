# SPDX-License-Identifier: 0BSD
"""Station clock check and correction (GETTIME / SETTIME)."""
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from .config import Settings
from .davis.client import DavisClient

MAX_AUTO_DRIFT_S = 3600  # beyond this, something is misconfigured: report, never auto-correct
BOUNDARY_WINDOW_S = 30
VERIFY_TOLERANCE_S = 2


@dataclass
class ClockResult:
    """Outcome of one clock check: action taken, measured drift and reason."""
    drift_s: float | None
    action: Literal["ok", "synced", "skipped", "too_large", "failed"]
    reason: str | None = None


def near_archive_boundary(now: datetime, interval_min: int) -> bool:
    """True within ~30 s of an archive interval boundary (changing the clock there skews records)."""
    since = (now.minute % interval_min) * 60 + now.second
    return since < BOUNDARY_WINDOW_S or since > interval_min * 60 - BOUNDARY_WINDOW_S


async def check_and_sync(client: DavisClient, now: datetime, settings: Settings,
                         near_boundary: bool, catching_up: bool) -> ClockResult:
    """Compare the console clock with `now` and set it when the drift exceeds the limit."""
    if not settings.clock_sync:
        return ClockResult(None, "skipped", "clock sync disabled")
    if catching_up:
        return ClockResult(None, "skipped", "archive catch-up in progress")
    if near_boundary:
        return ClockResult(None, "skipped", "close to an archive interval boundary")
    started = time.monotonic()
    station = await client.gettime()
    drift = station.timestamp() - (now + timedelta(seconds=time.monotonic() - started)).timestamp()
    if abs(drift) <= settings.clock_max_drift:
        return ClockResult(drift, "ok")
    if abs(drift) > MAX_AUTO_DRIFT_S:
        return ClockResult(drift, "too_large",
                           f"station clock off by {drift:.0f} s: check STATION_TZ and the console")
    target = now + timedelta(seconds=time.monotonic() - started)
    await client.settime(target.astimezone(now.tzinfo).replace(tzinfo=None))
    check = await client.gettime()
    remaining = check.timestamp() - (now + timedelta(seconds=time.monotonic() - started)).timestamp()
    if abs(remaining) > VERIFY_TOLERANCE_S:
        return ClockResult(drift, "failed", f"still {remaining:.1f} s off after SETTIME")
    return ClockResult(drift, "synced")


def seconds_to_slot(now: float, period_s: int, offset_s: int) -> float:
    """Seconds from `now` (epoch) to the next instant `k * period_s + offset_s`, always > 0."""
    return period_s - (now - offset_s) % period_s
