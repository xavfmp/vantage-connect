# SPDX-License-Identifier: 0BSD
"""A fake WeatherLinkIP: asyncio TCP server speaking enough of the Davis protocol for tests.

Like the real datalogger it serves a single client at a time.
Run standalone with `python -m tests.fake_station --port 22222`.
"""
import argparse
import asyncio
import struct
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from tests.davis_builders import (
    build_archive_record, build_loop, build_loop2, build_page, davis_date, davis_time, with_crc,
)
from vantage_connect.davis.crc import crc16_ccitt

ACK, NAK, ESC = b"\x06", b"\x21", b"\x1b"


class FakeStation:
    def __init__(self, tz: str = "Europe/Paris", archive_period_min: int = 5):
        self.tz = ZoneInfo(tz)
        self.archive_period_min = archive_period_min
        self.archive: list[tuple[datetime, bytes]] = []  # (naive local time, record bytes)
        self.loop_kwargs: dict = {}
        self.loop2_kwargs: dict = {}
        self.loop_delay = 0.0
        self.drift = timedelta(0)
        self.settime_calls: list[datetime] = []
        self.corrupt_page_once: int | None = None  # page index whose first transmission is corrupted
        self.drop_during_dmp_page: int | None = None
        self.drop_after_loops: int | None = None
        # DMPAFT stamps the console fails to find: it then dumps its whole memory
        self.unmatched_stamps: set[datetime] = set()
        self.pages_sent = 0
        self.connections = 0
        self.refused = 0
        self._busy = False
        self._writers: list[asyncio.StreamWriter] = []
        self._server: asyncio.Server | None = None
        self.port = 0

    # -- helpers -----------------------------------------------------------
    def add_record(self, local_dt: datetime, **kw) -> None:
        self.archive.append((local_dt, build_archive_record(local_dt, **kw)))
        self.archive.sort(key=lambda x: x[0])

    def now(self) -> datetime:
        return datetime.now(self.tz).replace(tzinfo=None, microsecond=0) + self.drift

    # -- lifecycle -----------------------------------------------------------
    async def __aenter__(self) -> "FakeStation":
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *exc) -> None:
        await self.disconnect_clients()
        self._server.close()
        try:
            await asyncio.wait_for(self._server.wait_closed(), 2)
        except asyncio.TimeoutError:
            pass

    async def disconnect_clients(self) -> None:
        for w in list(self._writers):
            w.close()

    # -- protocol ------------------------------------------------------------
    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if self._busy:
            self.refused += 1
            writer.close()
            return
        self._busy = True
        self.connections += 1
        self._writers.append(writer)
        try:
            while True:
                line = await reader.readline()
                if not line:
                    break
                cmd = line.strip().decode(errors="replace")
                if cmd == "":
                    writer.write(b"\n\r")
                elif cmd.startswith("LPS"):
                    await self._lps(writer, int(cmd.split()[2]))
                elif cmd == "DMPAFT":
                    await self._dmpaft(reader, writer)
                elif cmd == "GETTIME":
                    writer.write(ACK)
                    n = self.now()
                    writer.write(with_crc(bytes([n.second, n.minute, n.hour, n.day, n.month,
                                                 n.year - 1900])))
                elif cmd == "SETTIME":
                    writer.write(ACK)
                    data = await reader.readexactly(8)
                    if crc16_ccitt(data) != 0:
                        writer.write(NAK)
                    else:
                        s, mi, h, d, mo, y = data[:6]
                        new = datetime(y + 1900, mo, d, h, mi, s)
                        self.settime_calls.append(new)
                        self.drift = new - (datetime.now(self.tz).replace(tzinfo=None))
                        writer.write(ACK)
                elif cmd.startswith("EEBRD"):
                    writer.write(ACK)
                    writer.write(with_crc(bytes([self.archive_period_min])))
                else:
                    writer.write(NAK)
                await writer.drain()
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            self._busy = False
            writer.close()

    async def _lps(self, writer, n: int) -> None:
        writer.write(ACK)
        for i in range(n):
            if self.drop_after_loops is not None and i >= self.drop_after_loops:
                writer.close()
                return
            pkt = (build_loop(**self.loop_kwargs) if i % 2 == 0
                   else build_loop2(**{**self.loop_kwargs, **self.loop2_kwargs}))
            writer.write(pkt)
            await writer.drain()
            if self.loop_delay:
                await asyncio.sleep(self.loop_delay)

    async def _dmpaft(self, reader, writer) -> None:
        writer.write(ACK)
        await writer.drain()
        stamp = await reader.readexactly(6)
        if crc16_ccitt(stamp) != 0:
            writer.write(NAK)
            return
        date, time_ = struct.unpack("<HH", stamp[:4])
        after = [i for i, (dt, _) in enumerate(self.archive)
                 if (davis_date(dt), davis_time(dt)) > (date, time_)]
        if (date, time_) in {(davis_date(d), davis_time(d)) for d in self.unmatched_stamps}:
            after = list(range(len(self.archive)))
        writer.write(ACK)
        if not after:
            writer.write(with_crc(struct.pack("<HH", 0, 0)))
            await reader.readexactly(1)
            return
        i0 = after[0]
        first_page, first_index = i0 // 5, i0 % 5
        recs = [r for _, r in self.archive]
        pages = [build_page(p & 0xFF, recs[p * 5:(p + 1) * 5])
                 for p in range(first_page, (len(recs) + 4) // 5)]
        writer.write(with_crc(struct.pack("<HH", len(pages), first_index)))
        await writer.drain()
        await reader.readexactly(1)  # ACK from client
        for n, page in enumerate(pages):
            to_send = page
            if self.corrupt_page_once == n:
                bad = bytearray(page)
                bad[10] ^= 0x01
                to_send = bytes(bad)
                self.corrupt_page_once = None
            if self.drop_during_dmp_page == n:
                writer.write(to_send[:100])
                await writer.drain()
                writer.close()
                return
            writer.write(to_send)
            self.pages_sent += 1
            await writer.drain()
            reply = await reader.readexactly(1)
            if reply == NAK:
                writer.write(page)
                await writer.drain()
                reply = await reader.readexactly(1)
            if reply == ESC:
                return


async def _main(port: int) -> None:
    async with FakeStation() as fs:
        fs._server.close()
        fs._server = await asyncio.start_server(fs._handle, "0.0.0.0", port)
        print(f"fake WeatherLinkIP on port {port}")
        await asyncio.Event().wait()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=22222)
    asyncio.run(_main(ap.parse_args().port))
