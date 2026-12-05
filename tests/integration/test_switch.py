"""Main switch and shutdown lock switch tests."""

from datetime import timedelta

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    async_capture_events,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.advanced_device.const import DOMAIN
from custom_components.advanced_device.core.model import Status
from custom_components.advanced_device.core.profiles import get_profile

from .cycle_helpers import set_power

SWITCH = "switch.plug"
POWER = "sensor.plug_power"


def _eid(hass, entry, platform, key):
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")


def _turn_off_targets(calls):
    return [
        data.get("entity_id")
        for domain, service, data in calls
        if domain == "switch" and service == "turn_off"
    ]


async def _run_to_running(hass, entry, freezer):
    freezer.tick(timedelta(seconds=entry.options["running_s"]))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()


async def test_main_switch_off_with_protection_waits(hass, entry_protected, freezer, service_calls):
    hass.states.async_set(POWER, "50", {"unit_of_measurement": "W"})
    script_calls = async_mock_service(hass, "script", "turn_on")
    assert await hass.config_entries.async_setup(entry_protected.entry_id)
    await hass.async_block_till_done()
    await _run_to_running(hass, entry_protected, freezer)
    assert entry_protected.runtime_data.machine.status == Status.RUNNING

    await hass.services.async_call(
        "switch",
        "turn_off",
        {"entity_id": _eid(hass, entry_protected, "switch", "main")},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert entry_protected.runtime_data.machine.status == Status.SHUTTING_DOWN
    assert hass.states.get(SWITCH).state == "on"
    assert SWITCH not in _turn_off_targets(service_calls)
    assert [c.data["entity_id"] for c in script_calls] == ["script.pre"]


async def test_main_switch_off_without_protection(hass, entry, service_calls):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _eid(hass, entry, "switch", "main")}, blocking=True
    )
    await hass.async_block_till_done()

    assert SWITCH in _turn_off_targets(service_calls)


async def test_protection_switch_rejects_standby_zero(hass, entry_standby_zero):
    assert await hass.config_entries.async_setup(entry_standby_zero.entry_id)
    await hass.async_block_till_done()
    protection = _eid(hass, entry_standby_zero, "switch", "protection")
    assert protection is not None

    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "switch", "turn_on", {"entity_id": protection}, blocking=True
        )


async def test_no_power_entities_absent(hass, entry_no_power):
    assert await hass.config_entries.async_setup(entry_no_power.entry_id)
    await hass.async_block_till_done()

    assert _eid(hass, entry_no_power, "switch", "protection") is None
    assert _eid(hass, entry_no_power, "sensor", "shutdown_at") is None
    assert _eid(hass, entry_no_power, "sensor", "status") is not None


async def test_icon_follows_status(hass, entry):
    profile = get_profile("generic")
    hass.states.async_set(SWITCH, "off")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    main = _eid(hass, entry, "switch", "main")
    assert hass.states.get(main).attributes["icon"] == profile.icons[Status.OFF]

    hass.states.async_set(SWITCH, "on")
    await hass.async_block_till_done()
    assert hass.states.get(main).attributes["icon"] == profile.icons[Status.STARTING]


async def test_restart_during_shutting_down_keeps_on(hass, entry_protected, freezer, service_calls):
    hass.states.async_set(POWER, "50", {"unit_of_measurement": "W"})
    async_mock_service(hass, "script", "turn_on")
    assert await hass.config_entries.async_setup(entry_protected.entry_id)
    await hass.async_block_till_done()
    await _run_to_running(hass, entry_protected, freezer)
    await hass.services.async_call(
        "switch",
        "turn_off",
        {"entity_id": _eid(hass, entry_protected, "switch", "main")},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert entry_protected.runtime_data.machine.status == Status.SHUTTING_DOWN
    service_calls.clear()

    assert await hass.config_entries.async_reload(entry_protected.entry_id)
    await hass.async_block_till_done()

    assert entry_protected.runtime_data.machine.status != Status.SHUTTING_DOWN
    assert SWITCH not in _turn_off_targets(service_calls)


async def test_custom_icon_overrides_profile(hass, entry):
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "icons": {"off": "mdi:rocket"}}
    )
    hass.states.async_set(SWITCH, "off")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    main = _eid(hass, entry, "switch", "main")
    assert hass.states.get(main).attributes["icon"] == "mdi:rocket"


async def test_failed_switch_off_aborts_shutdown(hass, freezer, entry_protected):
    entry = entry_protected
    hass.config_entries.async_update_entry(entry, options={**entry.options, "delay_s": 30})
    hass.states.async_set(SWITCH, "on")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    events = async_capture_events(hass, f"{DOMAIN}_shutdown_aborted")
    await set_power(hass, freezer, 0.5, 90)
    assert entry.runtime_data.machine.status == Status.STANDBY

    async def _fail(call):
        raise HomeAssistantError("switch unreachable")

    hass.services.async_register("switch", "turn_off", _fail)
    await entry.runtime_data.async_turn_off()
    assert entry.runtime_data.machine.status == Status.SHUTTING_DOWN
    await set_power(hass, freezer, 0.5, 40)

    assert entry.runtime_data.machine.status == Status.STANDBY
    assert events and events[-1].data["reason"] == "switch_failed"


async def test_main_switch_unavailable_with_plug(hass, entry, plug_device):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    main = _eid(hass, entry, "switch", "main")
    assert hass.states.get(main).state != "unavailable"

    hass.states.async_set(SWITCH, "unavailable")
    await hass.async_block_till_done()
    assert hass.states.get(main).state == "unavailable"

    hass.states.async_set(SWITCH, "on")
    await hass.async_block_till_done()
    assert hass.states.get(main).state != "unavailable"
