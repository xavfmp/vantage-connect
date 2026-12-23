# SPDX-License-Identifier: 0BSD
"""Command line entry point: `vantage-connect serve` and `vantage-connect import-weewx`.
"""
import argparse
import asyncio
import logging
import os
import sys

from .api import create_app
from .collector import Collector
from .config import _cached
from .davis.client import DavisClient
from .db import Database
from .importer import import_weewx, iter_weewx_mysql
from .infoclimat import InfoclimatPublisher
from .publish import UploadPublisher
from .realtime import RealtimeWriter
from .state import LiveState


def build_app():
    """Create the ASGI application from the environment settings."""
    s = _cached()
    db, state = Database(), LiveState()
    writer = RealtimeWriter(s, db) if s.realtime_txt_enabled else None
    collector = Collector(
        s, db, state,
        lambda: DavisClient(s.station_host, s.station_port, s.station_tz, s.rain_click_mm),
        on_observation=writer)
    background = [InfoclimatPublisher(s, db).run] if s.static_enabled else []
    uploads = UploadPublisher(s, db)
    if uploads.services:
        background.append(uploads.run)
    return create_app(s, db, state, collector, background=background)


def main(argv: list[str] | None = None) -> int:
    """Entry point of the `vantage-connect` command; returns the process exit code."""
    parser = argparse.ArgumentParser(prog="vantage-connect")
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="collect from the station and serve the API")
    serve.add_argument("--host", default="0.0.0.0")
    serve.add_argument("--port", type=int, default=8000)
    imp = sub.add_parser("import-weewx", help="import a WeeWX MySQL archive table")
    imp.add_argument("--host", required=True)
    imp.add_argument("--port", type=int, default=3306)
    imp.add_argument("--user", required=True)
    imp.add_argument("--password", default=os.environ.get("WEEWX_DB_PASSWORD"))
    imp.add_argument("--database", required=True)
    imp.add_argument("--table", default="archive")
    imp.add_argument("--db-path", default=os.environ.get("DB_PATH", "/data/vantage.db"))
    imp.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if args.command == "serve":
        import uvicorn

        uvicorn.run(build_app(), host=args.host, port=args.port, log_level="info")
    if args.command == "import-weewx":
        return asyncio.run(_import(args))
    return 0


async def _import(args) -> int:
    db = Database()
    await db.open(args.db_path)
    try:
        rows = iter_weewx_mysql(host=args.host, port=args.port, user=args.user,
                                password=args.password or "", database=args.database,
                                table=args.table)
        r = await import_weewx(rows, db, dry_run=args.dry_run)
    finally:
        await db.close()
    mode = "DRY RUN - nothing written" if args.dry_run else "done"
    print(f"import {mode}: read={r.read} converted={r.converted} "
          f"inserted={r.inserted} skipped={r.skipped} first_ts={r.first_ts} last_ts={r.last_ts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
