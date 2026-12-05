"""Cycle events, cycle and operating sensors, problem flag and maintenance entities."""

from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import async_capture_events

from custom_components.advanced_device.const import DOMAIN

from .cycle_helpers import POWER, SWITCH, run_cycle, set_power


def _eid(hass, entry, platform: str, key: str) -> str | None:
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")


async def test_cycle_events_fired(hass, entry, freezer):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    started = async_capture_events(hass, f"{DOMAIN}_cycle_started")
    finished = async_capture_events(hass, f"{DOMAIN}_cycle_finished")

    await run_cycle(hass, freezer)

    assert len(started) == 1
    assert len(finished) == 1
    for event in (started[0], finished[0]):
        assert event.data["entry_id"] == entry.entry_id
        assert event.data["device_id"]
        assert event.data["name"] == entry.title
    data = finished[0].data
    assert data["duration_s"] > 0
    assert data["energy_kwh"] > 0
    assert "cost" in data
    assert data["cost"] is None


async def test_cycle_sensors_update(hass, entry, freezer):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await run_cycle(hass, freezer)

    duration = hass.states.get(_eid(hass, entry, "sensor", "last_cycle_duration"))
    energy = hass.states.get(_eid(hass, entry, "sensor", "last_cycle_energy"))
    cycles = hass.states.get(_eid(hass, entry, "sensor", "cycles"))
    end = hass.states.get(_eid(hass, entry, "sensor", "last_cycle_end"))
    assert float(duration.state) > 0
    assert float(energy.state) > 0
    assert cycles.state == "1"
    assert end.state not in ("unknown", "unavailable")
    # No price sensor configured: no cost entity.
    assert _eid(hass, entry, "sensor", "last_cycle_cost") is None


async def test_problem_on_power_missing(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    problem = _eid(hass, entry, "binary_sensor", "problem")
    assert hass.states.get(problem).state == "off"

    hass.states.async_set(POWER, "unavailable")
    await hass.async_block_till_done()

    state = hass.states.get(problem)
    assert state.state == "on"
    assert state.attributes["reasons"] == ["power_missing"]


async def test_maintenance_reset_button(hass, entry_maintenance, freezer):
    entry = entry_maintenance
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    due = _eid(hass, entry, "binary_sensor", "maintenance_due")
    button = _eid(hass, entry, "button", "reset_maintenance")
    assert hass.states.get(due).state == "off"

    hass.states.async_set(SWITCH, "on")
    await hass.async_block_till_done()
    await set_power(hass, freezer, 50, 3700, step=60)
    assert hass.states.get(due).state == "on"

    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    await hass.async_block_till_done()
    assert hass.states.get(due).state == "off"


async def test_entities_removed_when_maintenance_disabled(hass, entry_maintenance):
    entry = entry_maintenance
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert _eid(hass, entry, "button", "reset_maintenance") is not None
    assert _eid(hass, entry, "binary_sensor", "maintenance_due") is not None

    hass.config_entries.async_update_entry(entry, options={**entry.options, "maintenance_h": 0})
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert _eid(hass, entry, "button", "reset_maintenance") is None
    assert _eid(hass, entry, "binary_sensor", "maintenance_due") is None


async def test_no_power_entities_only_operating_hours(hass, entry_no_power):
    entry = entry_no_power
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    registered = {
        reg.unique_id
        for reg in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    }
    assert registered == {
        f"{entry.entry_id}_main",
        f"{entry.entry_id}_status",
        f"{entry.entry_id}_one_time_lock",
        f"{entry.entry_id}_one_time_lock_until",
        f"{entry.entry_id}_force_off",
        f"{entry.entry_id}_operating_hours",
        f"{entry.entry_id}_operating_hours_since_maintenance",
    }


async def test_cost_entity_with_price(hass, entry, freezer):
    hass.states.async_set("sensor.price", "0.30")
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "price_entity": "sensor.price"}
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    await run_cycle(hass, freezer)

    cost = hass.states.get(_eid(hass, entry, "sensor", "last_cycle_cost"))
    assert cost is not None
    assert cost.attributes["unit_of_measurement"] == hass.config.currency
    assert float(cost.state) > 0
