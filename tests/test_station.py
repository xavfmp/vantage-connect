# SPDX-License-Identifier: 0BSD
"""GET /api/station: what a user interface needs to know about the station."""
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest
from pydantic import ValidationError

from tests.test_api import settings
from vantage_connect.api import create_app
from vantage_connect.db import Database
from vantage_connect.state import LiveState


async def get(s) -> dict:
    app = create_app(s, Database(), LiveState())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                 base_url="http://t") as client:
        response = await client.get("/api/station")
    assert response.status_code == 200
    return response.json()


async def test_defaults_without_a_position():
    body = await get(settings())
    assert body == {"name": "", "language": "en", "units": "metric", "timezone": "Europe/Paris",
                    "latitude": None, "longitude": None, "sunrise": None, "sunset": None}


async def test_name_language_units_and_todays_sun():
    body = await get(settings(station_name="Harbour", web_language="fr", web_units="imperial",
                              station_latitude=45.0, station_longitude=3.0))
    assert (body["name"], body["language"], body["units"]) == ("Harbour", "fr", "imperial")
    today = datetime.now(ZoneInfo("Europe/Paris")).date()
    rise, sset = (datetime.fromtimestamp(body[k], ZoneInfo("Europe/Paris"))
                  for k in ("sunrise", "sunset"))
    assert rise.date() == sset.date() == today
    assert rise < sset


@pytest.mark.parametrize("bad", [{"web_language": "de"}, {"web_units": "kelvin"}])
def test_unsupported_choices_are_refused(bad):
    with pytest.raises(ValidationError):
        settings(**bad)
