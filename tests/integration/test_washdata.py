"""Optional WashData coupling: field, cycle events, release, mirror sensors, fallback."""

from dataclasses import asdict
from datetime import timedelta
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
)

from custom_components.advanced_device.const import (
    CONF_POWER_ENTITY,
    CONF_SWITCH_ENTITY,
    CONF_WASHDATA_ENTRY,
    DOMAIN,
)
from custom_components.advanced_device.core.profiles import get_profile

from .cycle_helpers import POWER, SWITCH, run_cycle, set_power

WASHDATA = "ha_washdata"
WD_KEYS = ("washer_state", "washer_program", "time_remaining", "cycle_progress")


def _loaded_washdata(hass):
    """A WashData entry in state LOADED; the link follows only loaded entries."""
    washdata = MockConfigEntry(domain=WASHDATA, title="Washer WD")
    washdata.add_to_hass(hass)
    washdata.mock_state(hass, ConfigEntryState.LOADED)
    return washdata


def _options(**overrides):
    options = {
        "profile": "generic",
        "hide_original": True,
        "protection": False,
        "delay_s": 0,
        "max_wait_s": 0,
        "reenable": False,
        "lock_default_min": 60,
        **asdict(get_profile("generic").power),
    }
    options.update(overrides)
    return options


def _wd_entities(hass, washdata):
    """Register the WashData entities with their translation keys."""
    ent_reg = er.async_get(hass)
    return {
        key: ent_reg.async_get_or_create(
            "sensor",
            WASHDATA,
            f"{washdata.entry_id}_{key}",
            config_entry=washdata,
            translation_key=key,
            suggested_object_id=f"washer_{key}",
        ).entity_id
        for key in WD_KEYS
    }


def _entry(hass, washdata, **overrides):
    """Advanced Device entry linked to ``washdata``; ``overrides`` go into the options."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Washer",
        data={CONF_SWITCH_ENTITY: SWITCH, CONF_POWER_ENTITY: POWER},
        options=_options(**{CONF_WASHDATA_ENTRY: washdata.entry_id}, **overrides),
        unique_id=SWITCH,
    )
    entry.add_to_hass(hass)
    return entry


async def _setup(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _extras_keys(hass) -> set:
    with patch("custom_components.advanced_device.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                "name": "Washer",
                "profile": "generic",
                "switch_entity": SWITCH,
                "hide_original": True,
            },
        )
    assert result["step_id"] == "extras"
    keys = {getattr(marker, "schema", marker) for marker in result["data_schema"].schema}
    hass.config_entries.flow.async_abort(result["flow_id"])
    return keys


async def test_field_hidden_without_washdata(hass):
    assert CONF_WASHDATA_ENTRY not in await _extras_keys(hass)

    MockConfigEntry(domain=WASHDATA, title="Washer WD").add_to_hass(hass)

    assert CONF_WASHDATA_ENTRY in await _extras_keys(hass)


async def test_cycles_follow_washdata_events(hass, freezer, plug_device):
    washdata = _loaded_washdata(hass)
    _wd_entities(hass, washdata)
    entry = _entry(hass, washdata)
    await _setup(hass, entry)

    started = async_capture_events(hass, "advanced_device_cycle_started")
    finished = async_capture_events(hass, "advanced_device_cycle_finished")

    hass.bus.async_fire("ha_washdata_cycle_started", {"entry_id": "other-entry"})
    await hass.async_block_till_done()
    assert started == []

    hass.bus.async_fire("ha_washdata_cycle_started", {"entry_id": washdata.entry_id})
    await hass.async_block_till_done()
    assert len(started) == 1

    freezer.tick(timedelta(seconds=120))
    hass.bus.async_fire("ha_washdata_cycle_ended", {"entry_id": washdata.entry_id})
    await hass.async_block_till_done()
    assert len(finished) == 1


async def test_release_only_on_finished(hass, freezer, plug_device, service_calls):
    washdata = _loaded_washdata(hass)
    wd = _wd_entities(hass, washdata)
    entry = _entry(hass, washdata, protection=True)
    hass.states.async_set(SWITCH, "on")
    hass.states.async_set(wd["washer_state"], "running")
    await _setup(hass, entry)

    hass.bus.async_fire("ha_washdata_cycle_started", {"entry_id": washdata.entry_id})
    await hass.async_block_till_done()
    await set_power(hass, freezer, 50, 60)

    # User requests off while WashData says running: the plug must stay on.
    await entry.runtime_data.async_turn_off()
    await set_power(hass, freezer, 0, 120)
    assert not [c for c in service_calls if c[1] == "turn_off"]

    hass.states.async_set(wd["washer_state"], "finished")
    await hass.async_block_till_done()
    assert [c for c in service_calls if c[1] == "turn_off"]


async def test_external_off_tolerated_when_paused(hass, freezer, plug_device, service_calls):
    washdata = _loaded_washdata(hass)
    wd = _wd_entities(hass, washdata)
    entry = _entry(hass, washdata, protection=True, reenable=True)
    hass.states.async_set(SWITCH, "on")
    await _setup(hass, entry)

    hass.bus.async_fire("ha_washdata_cycle_started", {"entry_id": washdata.entry_id})
    await hass.async_block_till_done()
    hass.states.async_set(wd["washer_state"], "paused")
    await hass.async_block_till_done()

    hass.states.async_set(SWITCH, "off")
    await hass.async_block_till_done()
    assert not [c for c in service_calls if c[1] == "turn_on"]

    # Contrast: while running, an external off is re-enabled.
    hass.states.async_set(SWITCH, "on")
    hass.states.async_set(wd["washer_state"], "running")
    await hass.async_block_till_done()
    hass.states.async_set(SWITCH, "off")
    await hass.async_block_till_done()
    assert [c for c in service_calls if c[1] == "turn_on"]


async def test_mirror_sensors(hass, plug_device):
    washdata = _loaded_washdata(hass)
    wd = _wd_entities(hass, washdata)
    hass.states.async_set(wd["washer_program"], "cotton")
    hass.states.async_set(
        wd["time_remaining"], "42", {"unit_of_measurement": "min", "device_class": "duration"}
    )
    hass.states.async_set(wd["cycle_progress"], "55", {"unit_of_measurement": "%"})
    entry = _entry(hass, washdata)
    await _setup(hass, entry)

    ent_reg = er.async_get(hass)
    program = ent_reg.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_washdata_program")
    remaining = ent_reg.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_washdata_time_remaining"
    )
    progress = ent_reg.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_washdata_progress")

    assert hass.states.get(program).state == "cotton"
    assert hass.states.get(remaining).state == "42.0"
    assert hass.states.get(remaining).attributes["unit_of_measurement"] == "min"
    assert hass.states.get(remaining).attributes["device_class"] == "duration"
    assert hass.states.get(progress).state == "55.0"

    hass.states.async_set(wd["cycle_progress"], "80", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    assert hass.states.get(progress).state == "80.0"


async def test_missing_washdata_creates_repair_and_falls_back(hass, freezer, plug_device):
    washdata = MockConfigEntry(domain=WASHDATA, title="Washer WD")
    washdata.add_to_hass(hass)
    _wd_entities(hass, washdata)
    entry = _entry(hass, washdata)
    await hass.config_entries.async_remove(washdata.entry_id)
    await hass.async_block_till_done()

    await _setup(hass, entry)

    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.washdata is None
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"washdata_missing_{entry.entry_id}")
    assert issue is not None
    assert issue.translation_key == "washdata_missing"

    started = async_capture_events(hass, "advanced_device_cycle_started")
    finished = async_capture_events(hass, "advanced_device_cycle_finished")
    await run_cycle(hass, freezer)
    assert len(started) == 1
    assert len(finished) == 1


async def test_persistence_with_washdata_linked(hass, freezer, plug_device):
    washdata = _loaded_washdata(hass)
    _wd_entities(hass, washdata)
    entry = _entry(hass, washdata)
    await _setup(hass, entry)

    hass.bus.async_fire("ha_washdata_cycle_started", {"entry_id": washdata.entry_id})
    await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=120))
    hass.bus.async_fire("ha_washdata_cycle_ended", {"entry_id": washdata.entry_id})
    await hass.async_block_till_done()
    await entry.runtime_data.async_lock_once(600)
    assert entry.runtime_data.machine.cycles_total == 1

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.machine.cycles_total == 1
    assert entry.runtime_data.machine.lock_active


async def test_washdata_not_loaded_falls_back(hass, plug_device):
    washdata = MockConfigEntry(domain=WASHDATA, title="Washer WD")
    washdata.add_to_hass(hass)  # added but never set up: NOT_LOADED
    _wd_entities(hass, washdata)
    entry = _entry(hass, washdata)
    await _setup(hass, entry)

    assert entry.runtime_data.washdata is None
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"washdata_missing_{entry.entry_id}")
    assert issue is not None


async def test_remove_entry_deletes_washdata_issue(hass, plug_device):
    washdata = MockConfigEntry(domain=WASHDATA, title="Washer WD")
    washdata.add_to_hass(hass)
    entry = _entry(hass, washdata)
    await hass.config_entries.async_remove(washdata.entry_id)
    await hass.async_block_till_done()
    await _setup(hass, entry)
    issue_id = f"washdata_missing_{entry.entry_id}"
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is not None

    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
