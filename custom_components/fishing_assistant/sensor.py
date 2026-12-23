"""Fishing score sensors."""

from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import FishingConfigEntry, FishingCoordinator

PARALLEL_UPDATES = 0


def unique_id(location: str, fish: str) -> str:
    """Return the unique ID. Unchanged since 0.0.x so history is kept."""
    return f"{location.lower().replace(' ', '_')}_{fish}_score"


def window_status(
    forecast: dict[str, dict[str, Any]], now: datetime
) -> tuple[str, bool]:
    """Return the next top window and whether it is running right now."""
    today = forecast.get(now.date().isoformat(), {}).get("best_window")
    if today:
        start, end = today.split(" – ")
        current = now.strftime("%H:%M")
        if current < end:
            return f"Today: {today}", start <= current
    tomorrow_date = now.date() + timedelta(days=1)
    tomorrow = forecast.get(tomorrow_date.isoformat(), {}).get("best_window")
    if tomorrow:
        return f"Tomorrow: {tomorrow}", False
    return "No data", False


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FishingConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add one sensor per species."""
    coordinator = entry.runtime_data
    async_add_entities(
        FishScoreSensor(coordinator, fish) for fish in coordinator.data.forecasts
    )


class FishScoreSensor(CoordinatorEntity[FishingCoordinator], SensorEntity):
    """Today's fishing score for one species at one location."""

    _attr_has_entity_name = True
    _attr_translation_key = "fishing_score"
    _attr_state_class = SensorStateClass.MEASUREMENT
    # The seven-day forecast is too bulky to record on every change.
    _unrecorded_attributes = frozenset({"forecast"})

    def __init__(self, coordinator: FishingCoordinator, fish: str) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self._fish = fish
        settings = coordinator.settings
        name = settings["name"]
        self._attr_unique_id = unique_id(name, fish)
        self._attr_translation_placeholders = {"fish": fish.replace("_", " ").title()}
        self._attr_device_info = DeviceInfo(
            identifiers={
                (DOMAIN, f"{name}_{settings['latitude']}_{settings['longitude']}")
            },
            name=name,
            manufacturer="Fishing Assistant",
            model="Fish Score Sensor",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def _now(self) -> datetime:
        return dt_util.now(self.coordinator.data.timezone)

    @property
    def _forecast(self) -> dict[str, dict[str, Any]]:
        return self.coordinator.data.forecasts[self._fish]

    @property
    def available(self) -> bool:
        """Unavailable if the last update failed or has no data for today."""
        return super().available and self._now.date().isoformat() in self._forecast

    @property
    def native_value(self) -> int | None:
        """Return today's score."""
        today = self._forecast.get(self._now.date().isoformat())
        return today["score"] if today else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the location, forecast and next window."""
        settings = self.coordinator.settings
        next_window, active = window_status(self._forecast, self._now)
        return {
            "fish": self._fish,
            "location": settings["name"],
            "lat": settings["latitude"],
            "lon": settings["longitude"],
            "body_type": settings["body_type"],
            "timezone": self.coordinator.data.timezone_name,
            "elevation": self.coordinator.data.elevation,
            "forecast": self._forecast,
            "next_top_window": next_window,
            "window_active": active,
        }

    async def async_added_to_hass(self) -> None:
        """Refresh the state every minute so the window attributes stay current."""
        await super().async_added_to_hass()

        @callback
        def refresh(now: datetime) -> None:
            self.async_write_ha_state()

        self.async_on_remove(async_track_time_change(self.hass, refresh, second=0))

    @property
    def icon(self) -> str:
        """Return the icon."""
        return "mdi:fish"
