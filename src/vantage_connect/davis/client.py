# SPDX-License-Identifier: 0BSD
"""Async TCP client for a Davis WeatherLinkIP datalogger (single connection)."""
import asyncio
import struct
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from .crc import crc16_ccitt
from .frames import LOOP_LEN, PAGE_LEN, FrameError, parse_archive_page, parse_loop, parse_loop2

ACK, NAK, ESC = b"\x06", b"\x21", b"\x1b"
STAMP_MARGIN_S = 7200  # ask the console for 2 h before `after_ts` (ambiguous autumn hour)
MIN_STAMP_TS = 946684800  # 2000-01-01 UTC: Davis dates start in 2000


class StationError(Exception):
    """Network failure, timeout or unexpected reply from the station."""


@dataclass
class ArchiveChunk:
    """Rows of one archive download step; `complete` is False if more remain."""
    rows: list[dict]
    complete: bool  # False: the transfer was interrupted, more records remain


def _with_crc(body: bytes) -> bytes:
    return body + struct.pack(">H", crc16_ccitt(body))


class DavisClient:
    """Async client for the Vantage datalogger (one command at a time, one TCP client)."""
    def __init__(self, host: str, port: int, tz: str, rain_click_mm: float,
                 timeout: float = 5.0):
        self.host, self.port = host, port
        self.tz = ZoneInfo(tz)
        self.rain_click_mm = rain_click_mm
        self.timeout = timeout
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None

    # -- low level -------------------------------------------------------
    async def connect(self) -> None:
        """Open the TCP connection (call `wake` before the first command)."""
        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port), self.timeout)
        except (OSError, asyncio.TimeoutError) as e:
            raise StationError(f"cannot connect to {self.host}:{self.port}: {e}") from e

    async def close(self) -> None:
        """Close the connection (safe to call twice)."""
        if self._writer is not None:
            self._writer.close()
            try:
                await self._writer.wait_closed()
            except OSError:
                pass
        self._reader = self._writer = None

    async def _read(self, n: int) -> bytes:
        if self._reader is None:
            raise StationError("not connected")
        try:
            return await asyncio.wait_for(self._reader.readexactly(n), self.timeout)
        except (asyncio.IncompleteReadError, OSError, asyncio.TimeoutError) as e:
            raise StationError(f"read failed: {e!r}") from e

    async def _write(self, data: bytes) -> None:
        if self._writer is None:
            raise StationError("not connected")
        try:
            self._writer.write(data)
            await self._writer.drain()
        except OSError as e:
            raise StationError(f"write failed: {e!r}") from e

    async def wake(self) -> None:
        """Wake the console: send a newline (up to 3 tries) until it answers newline + carriage return."""
        last = None
        for _ in range(3):
            await self._write(b"\n")
            try:
                reply = await self._read(2)
                if reply == b"\n\r":
                    return
                last = f"unexpected reply {reply!r}"
            except StationError as e:
                last = e
                if self._reader is None or self._reader.at_eof():
                    raise
        raise StationError(f"console did not wake up: {last}")

    async def _command(self, cmd: str) -> None:
        await self.wake()
        await self._write(cmd.encode() + b"\n")
        if await self._read(1) != ACK:
            raise StationError(f"no ACK for {cmd!r}")

    # -- commands -----------------------------------------------------------
    async def read_loops(self, count: int) -> list[dict]:
        """Read `count` observations, each merging a LOOP and a LOOP2 packet."""
        await self._command(f"LPS 3 {2 * count}")
        out = []
        for _ in range(count):
            raw1, raw2 = await self._read(LOOP_LEN), await self._read(LOOP_LEN)
            try:
                out.append({**parse_loop(raw1, self.rain_click_mm),
                            **parse_loop2(raw2, self.rain_click_mm)})
            except FrameError as e:
                raise StationError(f"bad LOOP frame: {e}") from e
        return out

    async def archive_period(self) -> int:
        """Archive interval in minutes, read from the console EEPROM."""
        await self._command("EEBRD 2D 01")
        raw = await self._read(3)
        if crc16_ccitt(raw) != 0:
            raise StationError("bad CRC reading archive period")
        return raw[0]

    async def dmpaft(self, after_ts: int, interval_min: int) -> list[dict]:
        """Download all archive records with ts > after_ts (all-or-nothing)."""
        return (await self.dmpaft_chunk(after_ts, interval_min, None)).rows

    async def dmpaft_chunk(self, after_ts: int, interval_min: int,
                           max_pages: int | None,
                           margin_s: int = STAMP_MARGIN_S) -> ArchiveChunk:
        """Download archive records after `after_ts`, stopping (ESC) after `max_pages` pages.

        The console is asked for records from `margin_s` (2 h) before `after_ts`, so
        `max_pages` must be well above 5 pages for a chunked download to make progress.
        """
        stamp_ts = max(after_ts - margin_s, MIN_STAMP_TS)
        local = datetime.fromtimestamp(stamp_ts, self.tz)
        date = local.day + local.month * 32 + (local.year - 2000) * 512
        await self._command("DMPAFT")
        await self._write(_with_crc(struct.pack("<HH", date, local.hour * 100 + local.minute)))
        if await self._read(1) != ACK:
            raise StationError("DMPAFT stamp rejected")
        hdr = await self._read(6)
        if crc16_ccitt(hdr) != 0:
            await self._write(ESC)
            raise StationError("bad CRC in DMPAFT header")
        n_pages, first_index = struct.unpack("<HH", hdr[:4])
        await self._write(ACK)
        rows: list[dict] = []
        prev_ts = stamp_ts - 1
        complete = True
        for page_no in range(n_pages):
            interrupt = max_pages is not None and page_no + 1 == max_pages and page_no + 1 < n_pages
            page = await self._read_page(final=interrupt)
            parsed = parse_archive_page(page, self.tz, self.rain_click_mm, interval_min, prev_ts,
                                        start_index=first_index if page_no == 0 else 0)
            if parsed:
                prev_ts = parsed[-1]["ts"]
            rows.extend(parsed)
            if interrupt:
                complete = False
                break
        return ArchiveChunk([r for r in rows if r["ts"] > after_ts], complete)

    async def _read_page(self, final: bool = False) -> bytes:
        for attempt in range(2):
            page = await self._read(PAGE_LEN)
            if crc16_ccitt(page) == 0:
                await self._write(ESC if final else ACK)
                return page
            await self._write(NAK)
        await self._write(ESC)
        raise StationError("archive page failed CRC twice")

    async def gettime(self) -> datetime:
        """Console clock as a datetime in the station time zone."""
        await self._command("GETTIME")
        raw = await self._read(8)
        if crc16_ccitt(raw) != 0:
            raise StationError("bad CRC in GETTIME")
        s, mi, h, d, mo, y = raw[:6]
        return datetime(y + 1900, mo, d, h, mi, s, tzinfo=self.tz)

    async def settime(self, dt: datetime) -> None:
        """Set the console clock to the given datetime (interpreted in the station time zone)."""
        await self._command("SETTIME")
        await self._write(_with_crc(bytes([dt.second, dt.minute, dt.hour, dt.day, dt.month,
                                           dt.year - 1900])))
        if await self._read(1) != ACK:
            raise StationError("SETTIME rejected")
