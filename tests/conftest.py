"""Fixtures with simulated weather."""

import re
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.fishing_assistant.api import URL

TZ = "Europe/Berlin"


def weather(days: int = 7, start: datetime | None = None) -> dict:
    """Build an Open-Meteo style response starting today at the location."""
    first = (start or datetime.now(ZoneInfo(TZ))).date()
    midnight = datetime.combine(first, time())
    hours = [midnight + timedelta(hours=i) for i in range(days * 24)]
    count = len(hours)
    return {
        "timezone": TZ,
        "elevation": 533.0,
        "hourly": {
            "time": [value.strftime("%Y-%m-%dT%H:%M") for value in hours],
            "temperature_2m": [15.0] * count,
            "cloud_cover": [50] * count,
            "pressure_msl": [1015.0] * count,
            "precipitation": [0.0] * count,
            "wind_speed_10m": [4.0] * count,
        },
    }


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Load the integration from this repository."""


@pytest.fixture
def open_meteo(aioclient_mock):
    """Answer weather requests."""
    aioclient_mock.get(re.compile(re.escape(URL)), json=weather())
    return aioclient_mock
