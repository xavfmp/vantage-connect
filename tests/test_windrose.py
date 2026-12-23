# SPDX-License-Identifier: 0BSD
"""GET /api/windrose: how often the wind blew from each direction, by speed."""
import httpx
import pytest

from tests.test_api import db, row, settings, ts  # noqa: F401
from vantage_connect.api import create_app
from vantage_connect.state import LiveState


async def get(db, query):  # noqa: F811
    app = create_app(settings(), db, LiveState())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://t") as client:
        return await client.get(f"/api/windrose?{query}")


async def test_counts_by_sector_and_speed_class(db):  # noqa: F811
    samples = [(0.2, 90.0), (None, None), (4.0, None),          # calm, no data, no direction
               (2.0, 0.0), (2.0, 359.0), (4.0, 11.0),           # all north
               (7.0, 270.0), (20.0, 270.0), (3.0, 12.0)]        # west twice, NNE
    await db.insert_archive([row(ts(2026, 7, 1, 12, 5 * i), wind_speed_ms=s, wind_dir_deg=d)
                             for i, (s, d) in enumerate(samples)])
    body = (await get(db, "from=2026-07-01&to=2026-07-02")).json()
    assert body["bounds"] == [3, 6, 10, 15]
    assert (body["total"], body["calm"]) == (7, 1)
    assert len(body["sectors"]) == 16
    assert body["sectors"][0] == [2, 1, 0, 0, 0]
    assert body["sectors"][1] == [0, 1, 0, 0, 0]
    assert body["sectors"][12] == [0, 0, 1, 0, 1]


async def test_empty_period_and_bad_range(db):  # noqa: F811
    body = (await get(db, "from=2020-01-01&to=2020-01-02")).json()
    assert (body["total"], body["calm"]) == (0, 0)
    assert (await get(db, "from=2026-01-02&to=2026-01-01")).status_code == 400
