"""Persistence of counters, lock and protection, price wiring and store cleanup."""

from datetime import timedelta

import pytest
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    async_capture_events,
    async_fire_time_changed,
)

from custom_components.advanced_device.const import CONF_PRICE_ENTITY, CONF_PROTECTION, DOMAIN

SWITCH = "switch.plug"
POWER = "sensor.plug_power"
PRICE = "sensor.price"


async def _set_power(hass, freezer, watts: float, seconds: float, step: int = 10) -> None:
    """Report a power value every ``step`` seconds, so the smoother sees the time pass."""
    for _ in range(seconds // step):
        hass.states.async_set(POWER, str(watts), {"unit_of_measurement": "W"}, force_update=True)
        await hass.async_block_till_done()
        freezer.tick(timedelta(seconds=step))
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done()


async def _run_cycle(hass, freezer, entry) -> None:
    """Start a plug cycle and end it again with the generic profile."""
    hass.states.async_set(SWITCH, "on")
    await hass.async_block_till_done()
    await _set_power(hass, freezer, 50, 40)
    await _set_power(hass, freezer, 50, 120)
    await _set_power(hass, freezer, 0, 300)


async def test_counters_survive_reload(hass, entry, freezer):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await _run_cycle(hass, freezer, entry)
    assert entry.runtime_data.machine.cycles_total == 1

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.machine.cycles_total == 1


async def test_lock_restored_after_reload(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await entry.runtime_data.async_lock_once(600)
    assert entry.runtime_data.machine.lock_active

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.machine.lock_active


async def test_protection_restored_after_reload(hass, entry_protected):
    entry = entry_protected
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.machine.protection is True
    entry.runtime_data.set_protection(False)
    assert entry.runtime_data.machine.protection is False

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.machine.protection is False


async def test_store_removed_with_entry(hass, entry, hass_storage):
    key = f"{DOMAIN}.{entry.entry_id}"
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert key in hass_storage

    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert key not in hass_storage


async def test_price_feeds_cycle_cost(hass, entry, freezer):
    hass.states.async_set(PRICE, "0.30")
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_PRICE_ENTITY: PRICE}
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    events = async_capture_events(hass, f"{DOMAIN}_cycle_finished")

    await _run_cycle(hass, freezer, entry)

    assert len(events) == 1
    data = events[0].data
    assert data["energy_kwh"] > 0
    assert data["cost"] == pytest.approx(data["energy_kwh"] * 0.30)


async def test_options_protection_change_wins_over_store(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.machine.protection is False
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_PROTECTION: True})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.machine.protection is True
