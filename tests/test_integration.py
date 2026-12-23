"""Tests for setup, config flow and upgrades."""

import re
from datetime import timedelta

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.fishing_assistant.api import URL
from custom_components.fishing_assistant.const import DOMAIN

from .conftest import weather

MATCH = re.compile(re.escape(URL))
DATA = {
    "name": "Lake Starnberg",
    "latitude": 47.9,
    "longitude": 11.3,
    "fish": ["pike", "brown_trout"],
    "body_type": "lake",
    "timezone": "Europe/Berlin",
    "elevation": 500,
}
PIKE = "sensor.lake_starnberg_pike_fishing_score"
TROUT = "sensor.lake_starnberg_brown_trout_fishing_score"


async def setup(hass, data=DATA, version=2):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=data["name"],
        data=data,
        version=version,
        unique_id="47.90000_11.30000",
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_sensors(hass, open_meteo):
    await setup(hass)
    state = hass.states.get(PIKE)
    assert 0 <= int(state.state) <= 10
    assert state.attributes["friendly_name"] == "Lake Starnberg Pike Fishing Score"
    assert len(state.attributes["forecast"]) == 7
    assert state.attributes["elevation"] == 533.0
    assert state.attributes["next_top_window"] != "No data"
    assert hass.states.get(TROUT)
    # One request per location, not per species.
    assert open_meteo.call_count == 1


async def test_existing_entities_and_device_are_kept(hass, open_meteo):
    """IDs written by 0.0.x are matched, including a user's custom entity ID."""
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, version=2, title=DATA["name"])
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, "Lake Starnberg_47.9_11.3")},
    )
    er.async_get(hass).async_get_or_create(
        "sensor",
        DOMAIN,
        "lake_starnberg_pike_score",
        config_entry=entry,
        device_id=device.id,
        suggested_object_id="my_pike",
    )
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.my_pike").state != STATE_UNAVAILABLE
    assert hass.states.get(PIKE) is None
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert [item.id for item in devices] == [device.id]


async def test_version_1_entry_without_timezone(hass, open_meteo):
    data = {k: v for k, v in DATA.items() if k not in ("timezone", "elevation")}
    entry = await setup(hass, data, version=1)
    assert entry.version == 2
    assert hass.states.get(PIKE).attributes["timezone"] == "Europe/Berlin"
    assert open_meteo.mock_calls[0][1].query["timezone"] == "auto"


async def test_setup_retries_when_offline(hass, aioclient_mock):
    aioclient_mock.get(MATCH, status=500)
    entry = await setup(hass)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_unavailable_then_recovers(hass, open_meteo, freezer):
    await setup(hass)

    open_meteo.clear_requests()
    open_meteo.get(MATCH, exc=TimeoutError)
    freezer.tick(timedelta(hours=6, seconds=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(PIKE).state == STATE_UNAVAILABLE

    open_meteo.clear_requests()
    open_meteo.get(MATCH, json=weather(start=dt_util.now()))
    freezer.tick(timedelta(minutes=15, seconds=5))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(PIKE).state != STATE_UNAVAILABLE


async def test_options_remove_species(hass, open_meteo):
    entry = await setup(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"fish": [], "body_type": "lake"}
    )
    assert result["errors"] == {"fish": "fish_required"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"fish": ["pike"], "body_type": "river"}
    )
    await hass.async_block_till_done()
    assert hass.states.get(TROUT) is None
    assert er.async_get(hass).async_get(TROUT) is None
    assert hass.states.get(PIKE).attributes["body_type"] == "river"


def user_input(name="Ammersee", latitude=48.0, fish=("zander",)):
    return {
        "name": name,
        "location": {"latitude": latitude, "longitude": 11.1},
        "fish": list(fish),
        "body_type": "lake",
    }


async def start(hass):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )


async def test_config_flow(hass, open_meteo):
    result = await start(hass)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input()
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["latitude"] == 48.0
    assert result["data"]["timezone"] == "Europe/Berlin"
    assert hass.states.get("sensor.ammersee_zander_fishing_score")


async def test_config_flow_errors(hass, open_meteo):
    await setup(hass)
    result = await start(hass)

    for bad, field, error in (
        (user_input(name="lake starnberg"), "name", "name_exists"),
        (user_input(name="  "), "name", "name_required"),
        (user_input(fish=()), "fish", "fish_required"),
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], bad)
        assert result["errors"] == {field: error}

    open_meteo.clear_requests()
    open_meteo.get(MATCH, status=503)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], user_input()
    )
    assert result["errors"] == {"base": "cannot_connect"}


async def test_config_flow_duplicate_location(hass, open_meteo):
    await setup(hass)
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {**user_input(), "location": {"latitude": 47.9, "longitude": 11.3}},
    )
    assert result["reason"] == "already_configured"


async def test_unload(hass, open_meteo):
    entry = await setup(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
