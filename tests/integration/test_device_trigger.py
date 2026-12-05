"""Device triggers: listing, cycle events and status changes through automations."""

from datetime import timedelta

from homeassistant.components.automation import DOMAIN as AUTOMATION_DOMAIN
from homeassistant.components.device_automation import (
    DeviceAutomationType,
    async_get_device_automations,
)
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed, async_mock_service

from custom_components.advanced_device.const import DOMAIN

from .cycle_helpers import POWER, run_cycle


def _device_id(hass, entry):
    return dr.async_get(hass).async_get_device(identifiers={(DOMAIN, entry.entry_id)}).id


async def _automation_on(hass, device_id, trigger_type, **extra):
    trigger = {
        "platform": "device",
        "domain": DOMAIN,
        "device_id": device_id,
        "type": trigger_type,
        **extra,
    }
    assert await async_setup_component(
        hass,
        AUTOMATION_DOMAIN,
        {
            AUTOMATION_DOMAIN: {
                "alias": trigger_type,
                "trigger": [trigger],
                "action": {"service": "test.automation"},
            }
        },
    )
    await hass.async_block_till_done()


async def test_get_triggers(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    device_id = _device_id(hass, entry)

    triggers = await async_get_device_automations(hass, DeviceAutomationType.TRIGGER, [device_id])
    ours = [trigger for trigger in triggers[device_id] if trigger["domain"] == DOMAIN]
    types = {trigger["type"] for trigger in ours}
    assert types == {"cycle_started", "cycle_finished", "shutdown_blocked", "status_changed"}


async def test_cycle_finished_trigger_fires(hass, entry, freezer):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    calls = async_mock_service(hass, "test", "automation")
    await _automation_on(hass, _device_id(hass, entry), "cycle_finished")

    await run_cycle(hass, freezer)
    await hass.async_block_till_done()

    assert len(calls) == 1


async def test_status_changed_to_running_fires(hass, entry, freezer):
    hass.states.async_set(POWER, "50", {"unit_of_measurement": "W"})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    calls = async_mock_service(hass, "test", "automation")
    await _automation_on(hass, _device_id(hass, entry), "status_changed", to="running")

    freezer.tick(timedelta(seconds=entry.options["running_s"]))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()

    assert entry.runtime_data.machine.status.value == "running"
    assert len(calls) == 1
