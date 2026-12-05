"""One-time lock: switch, expiry, services, force off and restore after reload."""

from datetime import timedelta

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    async_capture_events,
    async_fire_time_changed,
)

from custom_components.advanced_device.const import DOMAIN

SWITCH = "switch.plug"


def _eid(hass, entry, platform, key):
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")


def _device_id(hass, entry):
    return dr.async_get(hass).async_get_device(identifiers={(DOMAIN, entry.entry_id)}).id


def _turn_off_targets(calls):
    return [
        data.get("entity_id")
        for domain, service, data in calls
        if domain == "switch" and service == "turn_off"
    ]


async def test_lock_switch_blocks_one_off(hass, entry, service_calls):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    blocked = async_capture_events(hass, f"{DOMAIN}_shutdown_blocked")

    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": _eid(hass, entry, "switch", "one_time_lock")},
        blocking=True,
    )
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": _eid(hass, entry, "switch", "main")}, blocking=True
    )
    await hass.async_block_till_done()

    assert hass.states.get(SWITCH).state == "on"
    assert SWITCH not in _turn_off_targets(service_calls)
    assert hass.states.get(_eid(hass, entry, "switch", "one_time_lock")).state == "off"
    assert [event.data["reason"] for event in blocked] == ["one_time_lock"]


async def test_lock_expires(hass, entry, freezer):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    lock = _eid(hass, entry, "switch", "one_time_lock")

    await hass.services.async_call("switch", "turn_on", {"entity_id": lock}, blocking=True)
    assert hass.states.get(lock).state == "on"

    freezer.tick(timedelta(seconds=3600))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()

    assert hass.states.get(lock).state == "off"


async def test_lock_service_custom_duration(hass, entry, freezer):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    now = dt_util.utcnow().timestamp()

    await hass.services.async_call(
        DOMAIN,
        "lock_shutdown",
        {"device_id": [_device_id(hass, entry)], "duration": {"minutes": 10}},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert entry.runtime_data.machine.lock_active
    assert entry.runtime_data.machine.lock_until == now + 600
    until = hass.states.get(_eid(hass, entry, "sensor", "one_time_lock_until"))
    # The state is serialized with whole-second precision.
    assert abs(dt_util.parse_datetime(until.state).timestamp() - (now + 600)) < 1


async def test_unlock_service(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await entry.runtime_data.async_lock_once(600)
    assert entry.runtime_data.machine.lock_active

    await hass.services.async_call(
        DOMAIN, "unlock_shutdown", {"device_id": [_device_id(hass, entry)]}, blocking=True
    )
    await hass.async_block_till_done()

    assert not entry.runtime_data.machine.lock_active
    lock = _eid(hass, entry, "switch", "one_time_lock")
    assert hass.states.get(lock).state == "off"
    until = _eid(hass, entry, "sensor", "one_time_lock_until")
    assert hass.states.get(until).state == "unknown"


async def test_force_off_ignores_lock(hass, entry, service_calls):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await entry.runtime_data.async_lock_once(None)
    await hass.services.async_call(
        "button", "press", {"entity_id": _eid(hass, entry, "button", "force_off")}, blocking=True
    )
    await hass.async_block_till_done()
    assert SWITCH in _turn_off_targets(service_calls)
    assert not entry.runtime_data.machine.lock_active

    service_calls.clear()
    await entry.runtime_data.async_lock_once(None)
    await hass.services.async_call(
        DOMAIN, "force_off", {"device_id": [_device_id(hass, entry)]}, blocking=True
    )
    await hass.async_block_till_done()
    assert SWITCH in _turn_off_targets(service_calls)
    assert not entry.runtime_data.machine.lock_active


async def test_lock_restored_after_reload(hass, entry, freezer):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await hass.services.async_call(
        "switch",
        "turn_on",
        {"entity_id": _eid(hass, entry, "switch", "one_time_lock")},
        blocking=True,
    )

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    lock = _eid(hass, entry, "switch", "one_time_lock")
    assert hass.states.get(lock).state == "on"
    assert entry.runtime_data.machine.lock_active
