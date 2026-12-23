# SPDX-License-Identifier: 0BSD
"""Capture raw frames from the real station into tests/fixtures/ (stop WeeWX first!).

Usage: python scripts/capture.py HOST [PORT] [TZ]
Writes loop.bin, loop2.bin and dmp_page.bin (one archive page from the last ~2 hours).
"""
import asyncio
import struct
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from vantage_connect.davis.client import ACK, DavisClient, _with_crc
from vantage_connect.davis.frames import LOOP_LEN, PAGE_LEN

OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures"


async def main(host: str, port: int, tz: str) -> None:
    c = DavisClient(host, port, tz, 0.2)
    await c.connect()
    await c._command("LPS 3 2")
    (OUT / "loop.bin").write_bytes(await c._read(LOOP_LEN))
    (OUT / "loop2.bin").write_bytes(await c._read(LOOP_LEN))
    local = datetime.fromtimestamp(time.time() - 7200, ZoneInfo(tz))
    date = local.day + local.month * 32 + (local.year - 2000) * 512
    await c._command("DMPAFT")
    await c._write(_with_crc(struct.pack("<HH", date, local.hour * 100 + local.minute)))
    assert await c._read(1) == ACK
    hdr = await c._read(6)
    await c._write(ACK)
    if struct.unpack("<H", hdr[:2])[0]:
        (OUT / "dmp_page.bin").write_bytes(await c._read(PAGE_LEN))
    await c._write(b"\x1b")
    await c.close()
    print("captured into", OUT)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 22222,
                     sys.argv[3] if len(sys.argv) > 3 else "Europe/Paris"))
