"""Status and shutdown time sensor tests."""

from datetime import timedelta

from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.advanced_device.const import DOMAIN
from custom_components.advanced_device.core.model import Status

SWITCH = "switch.plug"
POWER = "sensor.plug_power"


def _status_eid(hass, entry):
    return er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_status")


async def test_status_sensor_states(hass, entry, freezer):
    hass.states.async_set(SWITCH, "off")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    sensor = _status_eid(hass, entry)
    assert hass.states.get(sensor).state == "off"

    hass.states.async_set(SWITCH, "on")
    await hass.async_block_till_done()
    assert hass.states.get(sensor).state == "starting"

    hass.states.async_set(POWER, "50", {"unit_of_measurement": "W"})
    await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=entry.options["running_s"]))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert hass.states.get(sensor).state == "running"


async def test_status_unavailable_when_plug_unavailable(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    hass.states.async_set(SWITCH, "unavailable")
    await hass.async_block_till_done()

    assert entry.runtime_data.machine.status == Status.UNAVAILABLE
    assert hass.states.get(_status_eid(hass, entry)).state == "unavailable"
