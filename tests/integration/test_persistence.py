"""Persistence of counters, lock and protection, price wiring and store cleanup."""

import pytest
from pytest_homeassistant_custom_component.common import (
    async_capture_events,
)

from custom_components.advanced_device.const import CONF_PRICE_ENTITY, CONF_PROTECTION, DOMAIN

from .cycle_helpers import PRICE, run_cycle


async def test_counters_survive_reload(hass, entry, freezer):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await run_cycle(hass, freezer)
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

    await run_cycle(hass, freezer)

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
