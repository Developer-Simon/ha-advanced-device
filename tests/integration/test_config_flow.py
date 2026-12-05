"""Config flow tests for Advanced Device."""

from unittest.mock import patch

import pytest
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.advanced_device.const import DOMAIN
from custom_components.advanced_device.core.model import Status
from custom_components.advanced_device.core.profiles import PROFILES

SWITCH = "switch.washer_plug"
POWER = "sensor.washer_power"

pytestmark = pytest.mark.usefixtures("no_entry_setup")


def _user_input(**overrides):
    data = {
        "name": "Washer",
        "profile": "generic",
        "switch_entity": SWITCH,
        "hide_original": True,
    }
    data.update(overrides)
    return data


def _power_input(**overrides):
    data = {
        "standby_w": 1.0,
        "standby_s": 60,
        "idle_s": 120,
        "running_w": 10.0,
        "running_s": 30,
        "smoothing_s": 10,
    }
    data.update(overrides)
    return data


def _protection_input(**overrides):
    data = {
        "protection": False,
        "delay_s": 0,
        "max_wait_s": 0,
        "reenable": False,
        "lock_default_min": 60,
    }
    data.update(overrides)
    return data


def _extras_input(**overrides):
    data = {
        "maintenance_h": 0,
        **{f"icon_{status.value}": icon for status, icon in PROFILES["generic"].icons.items()},
    }
    data.update(overrides)
    return data


def _power_fields(schema):
    return {str(marker.schema) for marker in schema.schema}


async def _start(hass):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )


async def test_full_flow_with_power(hass):
    with patch("custom_components.advanced_device.async_setup_entry", return_value=True):
        result = await _start(hass)
        assert result["step_id"] == "user"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _user_input(power_entity=POWER)
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "power"

        result = await hass.config_entries.flow.async_configure(result["flow_id"], _power_input())
        assert result["step_id"] == "protection"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _protection_input(protection=True)
        )
        assert result["step_id"] == "extras"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], _extras_input())
        assert result["type"] is FlowResultType.CREATE_ENTRY

    assert result["title"] == "Washer"
    assert result["data"] == {"switch_entity": SWITCH, "power_entity": POWER}
    assert result["options"]["profile"] == "generic"
    assert result["options"]["hide_original"] is True
    assert result["options"]["standby_w"] == 1.0
    assert result["options"]["protection"] is True
    assert result["options"]["lock_default_min"] == 60


async def test_flow_without_power_skips_steps(hass):
    with patch("custom_components.advanced_device.async_setup_entry", return_value=True):
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], _user_input())
        assert result["step_id"] == "extras"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], _extras_input())

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"switch_entity": SWITCH}
    assert result["options"]["profile"] == "generic"
    assert result["options"]["hide_original"] is True
    assert "standby_w" not in result["options"]
    assert "auto_off_min" not in result["options"]


async def test_standby_above_running_error(hass):
    with patch("custom_components.advanced_device.async_setup_entry", return_value=True):
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _user_input(power_entity=POWER)
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _power_input(standby_w=20.0, running_w=10.0)
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "power"
    assert result["errors"] == {"base": "standby_above_running"}


async def test_protection_needs_standby(hass):
    with patch("custom_components.advanced_device.async_setup_entry", return_value=True):
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _user_input(power_entity=POWER)
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _power_input(standby_w=0.0)
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _protection_input(protection=True)
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "protection"
    assert result["errors"] == {"base": "protection_needs_standby"}


async def test_power_defaults_from_profile(hass):
    with patch("custom_components.advanced_device.async_setup_entry", return_value=True):
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _user_input(profile="washing_machine", power_entity=POWER)
        )

    assert result["step_id"] == "power"
    defaults = {
        marker.schema: marker.default()
        for marker in result["data_schema"].schema
        if marker.default is not vol.UNDEFINED
    }
    profile_power = PROFILES["washing_machine"].power
    assert defaults["standby_w"] == profile_power.standby_w
    assert defaults["standby_s"] == profile_power.standby_s
    assert defaults["idle_s"] == profile_power.idle_s
    assert defaults["running_w"] == profile_power.running_w
    assert defaults["running_s"] == profile_power.running_s
    assert defaults["smoothing_s"] == profile_power.smoothing_s


async def test_extras_step_saved(hass):
    with patch("custom_components.advanced_device.async_setup_entry", return_value=True):
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _user_input(power_entity=POWER)
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], _power_input())
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], _protection_input()
        )
        assert result["step_id"] == "extras"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            _extras_input(
                price_entity="sensor.tariff",
                auto_off_min=30,
                max_cycle_min=180,
                maintenance_h=100,
                icon_running="mdi:rocket",
            ),
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    options = result["options"]
    assert options["price_entity"] == "sensor.tariff"
    assert options["auto_off_min"] == 30
    assert options["max_cycle_min"] == 180
    assert options["maintenance_h"] == 100
    assert options["icons"]["running"] == "mdi:rocket"
    assert options["icons"]["off"] == PROFILES["generic"].icons[Status.OFF]
    assert not any(key.startswith("icon_") for key in options)


async def test_extras_without_power_hides_power_fields(hass):
    with patch("custom_components.advanced_device.async_setup_entry", return_value=True):
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], _user_input())

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "extras"
    fields = _power_fields(result["data_schema"])
    assert "maintenance_h" in fields
    assert "icon_running" in fields
    assert "price_entity" not in fields
    assert "auto_off_min" not in fields
    assert "max_cycle_min" not in fields


async def test_duplicate_switch_aborts(hass):
    existing = MockConfigEntry(
        domain=DOMAIN,
        unique_id=SWITCH,
        data={"switch_entity": SWITCH},
        options={},
    )
    existing.add_to_hass(hass)

    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], _user_input())

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
