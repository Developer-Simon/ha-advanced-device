"""Setup, device, original-switch visibility and runtime tests."""

from datetime import timedelta

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.advanced_device.const import CONF_HIDE_ORIGINAL, DOMAIN
from custom_components.advanced_device.core.model import Status

SWITCH = "switch.plug"
POWER = "sensor.plug_power"


async def test_setup_creates_device_via_plug(hass, entry, plug_device):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, entry.entry_id)})
    assert device is not None
    assert device.name == entry.title
    assert device.via_device_id == plug_device.id
    assert device.area_id == plug_device.area_id
    assert device.area_id is not None


async def test_original_hidden_and_restored_on_remove(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert er.async_get(hass).async_get(SWITCH).hidden_by == er.RegistryEntryHider.INTEGRATION

    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert er.async_get(hass).async_get(SWITCH).hidden_by is None


async def test_remove_keeps_user_hidden(hass, entry):
    er.async_get(hass).async_update_entity(SWITCH, hidden_by=er.RegistryEntryHider.USER)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()

    assert er.async_get(hass).async_get(SWITCH).hidden_by == er.RegistryEntryHider.USER


async def test_hide_option_off_unhides(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert er.async_get(hass).async_get(SWITCH).hidden_by == er.RegistryEntryHider.INTEGRATION

    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_HIDE_ORIGINAL: False}
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert er.async_get(hass).async_get(SWITCH).hidden_by is None


async def test_runtime_follows_plug_and_power(hass, entry, freezer):
    hass.states.async_set(SWITCH, "on")
    hass.states.async_set(POWER, "50", {"unit_of_measurement": "W"})

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    runtime = entry.runtime_data

    freezer.tick(timedelta(seconds=entry.options["running_s"]))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()

    assert runtime.machine.status == Status.RUNNING


async def test_unload(hass, entry):
    listeners_before = hass.bus.async_listeners().get("state_changed", 0)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.bus.async_listeners().get("state_changed", 0) > listeners_before

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.NOT_LOADED
    assert hass.bus.async_listeners().get("state_changed", 0) == listeners_before
