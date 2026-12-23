"""Config and options flow."""

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_LATITUDE, CONF_LOCATION, CONF_LONGITUDE, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import OpenMeteoError, async_fetch_forecast
from .const import (
    BODY_TYPES,
    CONF_BODY_TYPE,
    CONF_ELEVATION,
    CONF_FISH,
    CONF_TIMEZONE,
    DOMAIN,
)
from .fish_profiles import FISH_PROFILES

FISH_SELECTOR = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[
            selector.SelectOptionDict(value=fish, label=fish.replace("_", " ").title())
            for fish in sorted(FISH_PROFILES)
        ],
        multiple=True,
        mode=selector.SelectSelectorMode.DROPDOWN,
    )
)
BODY_SELECTOR = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=BODY_TYPES,
        translation_key=CONF_BODY_TYPE,
        mode=selector.SelectSelectorMode.DROPDOWN,
    )
)


def _slug(name: str) -> str:
    return name.lower().replace(" ", "_")


class FishingAssistantConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a fishing location."""

    VERSION = 2

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for name, location, species and water type."""
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            latitude = user_input[CONF_LOCATION][CONF_LATITUDE]
            longitude = user_input[CONF_LOCATION][CONF_LONGITUDE]
            await self.async_set_unique_id(f"{latitude:.5f}_{longitude:.5f}")
            self._abort_if_unique_id_configured()

            # Entity IDs are derived from the name, so it has to be unique.
            used = {
                _slug(entry.data.get(CONF_NAME, ""))
                for entry in self._async_current_entries()
            }
            if not name:
                errors[CONF_NAME] = "name_required"
            elif _slug(name) in used:
                errors[CONF_NAME] = "name_exists"
            elif not user_input[CONF_FISH]:
                errors[CONF_FISH] = "fish_required"
            else:
                try:
                    weather = await async_fetch_forecast(
                        async_get_clientsession(self.hass), latitude, longitude
                    )
                except OpenMeteoError:
                    errors["base"] = "cannot_connect"
                else:
                    return self.async_create_entry(
                        title=name,
                        data={
                            CONF_NAME: name,
                            CONF_LATITUDE: latitude,
                            CONF_LONGITUDE: longitude,
                            CONF_FISH: user_input[CONF_FISH],
                            CONF_BODY_TYPE: user_input[CONF_BODY_TYPE],
                            CONF_TIMEZONE: weather.get("timezone"),
                            CONF_ELEVATION: weather.get("elevation"),
                        },
                    )

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME): selector.TextSelector(),
                vol.Required(
                    CONF_LOCATION,
                    default={
                        CONF_LATITUDE: self.hass.config.latitude,
                        CONF_LONGITUDE: self.hass.config.longitude,
                    },
                ): selector.LocationSelector(),
                vol.Required(CONF_FISH): FISH_SELECTOR,
                vol.Required(CONF_BODY_TYPE, default="lake"): BODY_SELECTOR,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> "FishingOptionsFlow":
        """Return the options flow."""
        return FishingOptionsFlow()


class FishingOptionsFlow(OptionsFlowWithReload):
    """Change species and water type."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the options."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input[CONF_FISH]:
                return self.async_create_entry(data=user_input)
            errors[CONF_FISH] = "fish_required"

        current = {**self.config_entry.data, **self.config_entry.options}
        schema = vol.Schema(
            {
                vol.Required(CONF_FISH): FISH_SELECTOR,
                vol.Required(CONF_BODY_TYPE): BODY_SELECTOR,
            }
        )
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                schema, user_input or current
            ),
            errors=errors,
        )
