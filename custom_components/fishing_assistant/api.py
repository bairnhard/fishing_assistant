"""Minimal Open-Meteo client."""

from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout

URL = "https://api.open-meteo.com/v1/forecast"
HOURLY = (
    "temperature_2m",
    "cloud_cover",
    "pressure_msl",
    "precipitation",
    "wind_speed_10m",
)


class OpenMeteoError(Exception):
    """The forecast could not be fetched."""


async def async_fetch_forecast(
    session: ClientSession,
    latitude: float,
    longitude: float,
    timezone: str | None = None,
) -> dict[str, Any]:
    """Return seven days of hourly weather in the location's local time."""
    params = {
        "latitude": str(latitude),
        "longitude": str(longitude),
        "hourly": ",".join(HOURLY),
        "timezone": timezone or "auto",
        "forecast_days": "7",
    }
    try:
        async with session.get(
            URL, params=params, timeout=ClientTimeout(total=15)
        ) as response:
            response.raise_for_status()
            data = await response.json()
        if not all(key in data["hourly"] for key in ("time", *HOURLY)):
            raise OpenMeteoError("Incomplete response")
    except (ClientError, TimeoutError, ValueError, KeyError, TypeError) as err:
        raise OpenMeteoError(str(err) or type(err).__name__) from err
    return data
