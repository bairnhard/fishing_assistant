"""The Fishing Assistant integration."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .coordinator import FishingConfigEntry, FishingCoordinator
from .sensor import unique_id

PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: FishingConfigEntry) -> bool:
    """Set up a fishing location."""
    coordinator = FishingCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    _remove_deselected_species(hass, entry, coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


def _remove_deselected_species(
    hass: HomeAssistant, entry: FishingConfigEntry, coordinator: FishingCoordinator
) -> None:
    """Delete sensors of species that were removed in the options."""
    wanted = {
        unique_id(coordinator.settings["name"], fish)
        for fish in coordinator.settings["fish"]
    }
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.unique_id not in wanted:
            registry.async_remove(entity.entity_id)


async def async_migrate_entry(hass: HomeAssistant, entry: FishingConfigEntry) -> bool:
    """Migrate version 1 entries. Missing timezones are now resolved on update."""
    if entry.version == 1:
        hass.config_entries.async_update_entry(entry, version=2)
    return entry.version == 2


async def async_unload_entry(hass: HomeAssistant, entry: FishingConfigEntry) -> bool:
    """Unload a fishing location."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
