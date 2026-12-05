"""Shared fixtures for integration tests."""

from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Allow Home Assistant to load custom_components in every integration test."""
    yield


PLUG_SWITCH = "switch.plug"
PLUG_POWER = "sensor.plug_power"


@pytest.fixture
async def plug_device(hass):
    """A plug device in an area, with its switch and power sensor registered to it."""
    from homeassistant.helpers import area_registry as ar
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    plug_owner = MockConfigEntry(domain="test", title="Plug")
    plug_owner.add_to_hass(hass)

    area = ar.async_get(hass).async_create("Kitchen")
    dev_reg = dr.async_get(hass)
    device = dev_reg.async_get_or_create(
        config_entry_id=plug_owner.entry_id,
        identifiers={("test", "plug-hw")},
        name="Plug",
    )
    device = dev_reg.async_update_device(device.id, area_id=area.id)

    ent_reg = er.async_get(hass)
    ent_reg.async_get_or_create(
        "switch", "test", "switch-uid", suggested_object_id="plug", device_id=device.id
    )
    ent_reg.async_get_or_create(
        "sensor",
        "test",
        "power-uid",
        suggested_object_id="plug_power",
        device_id=device.id,
    )

    hass.states.async_set(PLUG_SWITCH, "on")
    hass.states.async_set(PLUG_POWER, "0", {"unit_of_measurement": "W"})
    return device


def _options(**overrides):
    from dataclasses import asdict

    from custom_components.advanced_device.const import CONF_PROFILE
    from custom_components.advanced_device.core.profiles import get_profile

    options = {
        CONF_PROFILE: "generic",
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


def _add_entry(hass, *, power=True, options=None):
    from custom_components.advanced_device.const import (
        CONF_POWER_ENTITY,
        CONF_SWITCH_ENTITY,
        DOMAIN,
    )

    data = {CONF_SWITCH_ENTITY: PLUG_SWITCH}
    if power:
        data[CONF_POWER_ENTITY] = PLUG_POWER
    config = MockConfigEntry(
        domain=DOMAIN,
        title="Washer",
        data=data,
        options=_options() if options is None else options,
    )
    config.add_to_hass(hass)
    return config


@pytest.fixture
def entry(hass, plug_device):
    """Advanced Device entry for the plug, generic profile, no shutdown lock."""
    return _add_entry(hass)


@pytest.fixture
def entry_protected(hass, plug_device):
    """Entry with the shutdown lock on and a script as pre-action."""
    return _add_entry(hass, options=_options(protection=True, pre_action="script.pre"))


@pytest.fixture
def entry_maintenance(hass, plug_device):
    """Entry with a one-hour maintenance interval."""
    return _add_entry(hass, options=_options(maintenance_h=1))


@pytest.fixture
def entry_standby_zero(hass, plug_device):
    """Entry whose standby threshold is 0 W, so the shutdown lock is not allowed."""
    return _add_entry(hass, options=_options(standby_w=0.0))


@pytest.fixture
def entry_no_power(hass, plug_device):
    """Entry without a power sensor."""
    return _add_entry(hass, power=False)


@pytest.fixture
def service_calls(hass):
    """Record every service call as (domain, service, service_data)."""
    from homeassistant.const import EVENT_CALL_SERVICE
    from homeassistant.core import callback

    calls = []

    @callback
    def _record(event):
        calls.append((event.data["domain"], event.data["service"], event.data["service_data"]))

    hass.bus.async_listen(EVENT_CALL_SERVICE, _record)
    return calls


@pytest.fixture
async def no_entry_setup(hass):
    """Keep entry setup/unload mocked for the whole test, including the reload
    that OptionsFlowWithReload schedules after the flow finishes."""
    with (
        patch("custom_components.advanced_device.async_setup_entry", return_value=True),
        patch("custom_components.advanced_device.async_unload_entry", return_value=True),
    ):
        yield
        await hass.async_block_till_done()
