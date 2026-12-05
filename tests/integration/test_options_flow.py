"""Options flow and reconfigure flow tests for Advanced Device."""

from unittest.mock import patch

import pytest
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.advanced_device.const import DOMAIN
from custom_components.advanced_device.core.model import Status
from custom_components.advanced_device.core.profiles import PROFILES

SWITCH = "switch.washer_plug"
POWER = "sensor.washer_power"

pytestmark = pytest.mark.usefixtures("no_entry_setup")


def _current_options(**overrides):
    options = {
        "profile": "generic",
        "hide_original": True,
        "standby_w": 5.0,
        "standby_s": 60,
        "idle_s": 120,
        "running_w": 10.0,
        "running_s": 30,
        "smoothing_s": 10,
        "protection": False,
        "delay_s": 0,
        "max_wait_s": 0,
        "reenable": False,
        "lock_default_min": 60,
    }
    options.update(overrides)
    return options


def _entry(hass, *, power=True, options=None):
    data = {"switch_entity": SWITCH}
    if power:
        data["power_entity"] = POWER
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Washer",
        data=data,
        options=_current_options() if options is None else options,
        unique_id=SWITCH,
    )
    entry.add_to_hass(hass)
    return entry


async def _open_options(hass, entry):
    return await hass.config_entries.options.async_init(entry.entry_id)


def _extras_input(**overrides):
    data = {
        "maintenance_h": 0,
        **{f"icon_{status.value}": icon for status, icon in PROFILES["generic"].icons.items()},
    }
    data.update(overrides)
    return data


async def _to_extras(hass, entry, *, apply_profile=False):
    """Walk the options flow through init, power and protection up to the extras step."""
    result = await _open_options(hass, entry)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"profile": "generic", "apply_profile": apply_profile, "hide_original": True},
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "standby_w": 5.0,
            "standby_s": 60,
            "idle_s": 120,
            "running_w": 10.0,
            "running_s": 30,
            "smoothing_s": 10,
        },
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "protection": False,
            "delay_s": 0,
            "max_wait_s": 0,
            "reenable": False,
            "lock_default_min": 60,
        },
    )
    assert result["step_id"] == "extras"
    return result


async def test_options_profile_change_keeps_values(hass):
    entry = _entry(hass)
    with patch("custom_components.advanced_device.async_setup_entry", return_value=True):
        result = await _open_options(hass, entry)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {"profile": "dryer", "apply_profile": False, "hide_original": True},
        )
        assert result["step_id"] == "power"
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                "standby_w": 5.0,
                "standby_s": 60,
                "idle_s": 120,
                "running_w": 10.0,
                "running_s": 30,
                "smoothing_s": 10,
            },
        )
        assert result["step_id"] == "protection"
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                "protection": False,
                "delay_s": 0,
                "max_wait_s": 0,
                "reenable": False,
                "lock_default_min": 60,
            },
        )
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], _extras_input()
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["profile"] == "dryer"
    assert result["data"]["standby_w"] == 5.0
    assert "apply_profile" not in result["data"]


async def test_options_profile_change_applies_when_asked(hass):
    entry = _entry(hass)
    with patch("custom_components.advanced_device.async_setup_entry", return_value=True):
        result = await _open_options(hass, entry)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {"profile": "dryer", "apply_profile": True, "hide_original": True},
        )
        dryer = PROFILES["dryer"].power
        assert result["step_id"] == "power"
        defaults = {
            marker.schema: marker.default()
            for marker in result["data_schema"].schema
            if marker.default is not None
        }
        assert defaults["standby_w"] == dryer.standby_w
        assert defaults["running_w"] == dryer.running_w

        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                "standby_w": dryer.standby_w,
                "standby_s": dryer.standby_s,
                "idle_s": dryer.idle_s,
                "running_w": dryer.running_w,
                "running_s": dryer.running_s,
                "smoothing_s": dryer.smoothing_s,
            },
        )
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                "protection": PROFILES["dryer"].protection,
                "delay_s": 0,
                "max_wait_s": 0,
                "reenable": False,
                "lock_default_min": 60,
            },
        )
        assert result["step_id"] == "extras"
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], _extras_input()
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["standby_w"] == dryer.standby_w
    assert result["data"]["running_w"] == dryer.running_w
    assert result["data"]["protection"] == PROFILES["dryer"].protection


async def test_options_validation(hass):
    entry = _entry(hass)
    with patch("custom_components.advanced_device.async_setup_entry", return_value=True):
        result = await _open_options(hass, entry)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {"profile": "generic", "apply_profile": False, "hide_original": True},
        )
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                "standby_w": 20.0,
                "standby_s": 60,
                "idle_s": 120,
                "running_w": 10.0,
                "running_s": 30,
                "smoothing_s": 10,
            },
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "power"
    assert result["errors"] == {"base": "standby_above_running"}


async def test_reconfigure_changes_entities(hass):
    entry = _entry(hass)
    with patch("custom_components.advanced_device.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "reconfigure"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"switch_entity": "switch.new_plug", "power_entity": POWER},
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["switch_entity"] == "switch.new_plug"
    assert entry.data["power_entity"] == POWER


async def test_options_without_power_goes_to_extras(hass):
    entry = _entry(hass, power=False, options={"profile": "generic", "hide_original": True})
    with patch("custom_components.advanced_device.async_setup_entry", return_value=True):
        result = await _open_options(hass, entry)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {"profile": "tv", "apply_profile": False, "hide_original": False},
        )
        assert result["step_id"] == "extras"
        fields = {str(marker.schema) for marker in result["data_schema"].schema}
        assert "maintenance_h" in fields
        assert "price_entity" not in fields
        assert "auto_off_min" not in fields
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], _extras_input()
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["profile"] == "tv"
    assert result["data"]["hide_original"] is False
    assert "standby_w" not in result["data"]


async def test_options_extras_roundtrip(hass):
    entry = _entry(hass)
    with patch("custom_components.advanced_device.async_setup_entry", return_value=True):
        result = await _to_extras(hass, entry)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"],
            _extras_input(
                price_entity="input_number.price",
                auto_off_min=45,
                max_cycle_min=120,
                maintenance_h=50,
                icon_off="mdi:lightbulb",
            ),
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["price_entity"] == "input_number.price"
    assert entry.options["auto_off_min"] == 45
    assert entry.options["max_cycle_min"] == 120
    assert entry.options["maintenance_h"] == 50
    assert entry.options["icons"]["off"] == "mdi:lightbulb"
    assert entry.options["icons"]["on"] == PROFILES["generic"].icons[Status.ON]
    assert not any(key.startswith("icon_") for key in entry.options)

    with patch("custom_components.advanced_device.async_setup_entry", return_value=True):
        result = await _to_extras(hass, entry)
    defaults = {
        marker.schema: marker.default()
        for marker in result["data_schema"].schema
        if marker.default is not vol.UNDEFINED
    }
    assert defaults["auto_off_min"] == 45
    assert defaults["max_cycle_min"] == 120
    assert defaults["maintenance_h"] == 50
    assert defaults["icon_off"] == "mdi:lightbulb"


async def test_options_drops_stale_washdata_link(hass):
    entry = _entry(hass, options=_current_options(washdata_entry="gone-entry"))
    with patch("custom_components.advanced_device.async_setup_entry", return_value=True):
        result = await _to_extras(hass, entry)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], _extras_input()
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert "washdata_entry" not in entry.options


async def test_reconfigure_unhides_old_switch(hass):
    ent_reg = er.async_get(hass)
    ent_reg.async_get_or_create("switch", "test", "old-uid", suggested_object_id="washer_plug")
    ent_reg.async_update_entity(SWITCH, hidden_by=er.RegistryEntryHider.INTEGRATION)
    entry = _entry(hass)
    with patch("custom_components.advanced_device.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"switch_entity": "switch.new_plug", "power_entity": POWER},
        )
    assert result["reason"] == "reconfigure_successful"
    assert ent_reg.async_get(SWITCH).hidden_by is None
