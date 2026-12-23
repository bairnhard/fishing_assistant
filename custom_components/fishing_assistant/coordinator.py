"""Fetch the weather once per location and score every species from it."""

import logging
from dataclasses import dataclass
from datetime import timedelta, tzinfo
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import OpenMeteoError, async_fetch_forecast
from .astro import week_events
from .const import CONF_BODY_TYPE, CONF_FISH, CONF_TIMEZONE, DOMAIN
from .fish_profiles import FISH_PROFILES
from .score import forecast_days, score_forecast

_LOGGER = logging.getLogger(__name__)

UPDATE_INTERVAL = timedelta(hours=6)
RETRY_INTERVAL = timedelta(minutes=15)

type FishingConfigEntry = ConfigEntry[FishingCoordinator]


@dataclass
class FishingData:
    """Result of one update."""

    timezone: tzinfo
    timezone_name: str
    elevation: float | None
    forecasts: dict[str, dict[str, dict[str, Any]]]


class FishingCoordinator(DataUpdateCoordinator[FishingData]):
    """Coordinator for one fishing location."""

    config_entry: FishingConfigEntry

    def __init__(self, hass: HomeAssistant, entry: FishingConfigEntry) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=UPDATE_INTERVAL,
        )
        self.settings: dict[str, Any] = {**entry.data, **entry.options}

    async def _async_update_data(self) -> FishingData:
        latitude = self.settings[CONF_LATITUDE]
        longitude = self.settings[CONF_LONGITUDE]
        try:
            weather = await async_fetch_forecast(
                async_get_clientsession(self.hass),
                latitude,
                longitude,
                self.settings.get(CONF_TIMEZONE),
            )
        except OpenMeteoError as err:
            self.update_interval = RETRY_INTERVAL
            raise UpdateFailed(f"Open-Meteo request failed: {err}") from err
        self.update_interval = UPDATE_INTERVAL

        name = weather.get("timezone") or self.settings.get(CONF_TIMEZONE)
        timezone = await dt_util.async_get_time_zone(name) if name else None
        timezone = timezone or dt_util.get_default_time_zone()

        hourly = weather["hourly"]
        events = await self.hass.async_add_executor_job(
            week_events, forecast_days(hourly), timezone, latitude, longitude
        )
        body_type = self.settings[CONF_BODY_TYPE]
        return FishingData(
            timezone=timezone,
            timezone_name=name or str(timezone),
            elevation=weather.get("elevation"),
            forecasts={
                fish: score_forecast(hourly, events, FISH_PROFILES[fish], body_type)
                for fish in self.settings[CONF_FISH]
                if fish in FISH_PROFILES
            },
        )
