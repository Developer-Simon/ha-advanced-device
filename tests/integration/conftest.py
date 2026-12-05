"""Shared fixtures for integration tests."""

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


@pytest.fixture
def entry(hass, plug_device):
    """Advanced Device entry for the plug, with the generic profile's defaults."""
    from dataclasses import asdict

    from custom_components.advanced_device.const import (
        CONF_POWER_ENTITY,
        CONF_PROFILE,
        CONF_PROTECTION,
        CONF_SWITCH_ENTITY,
        DOMAIN,
    )
    from custom_components.advanced_device.core.profiles import get_profile

    options = {
        CONF_PROFILE: "generic",
        "hide_original": True,
        CONF_PROTECTION: False,
        "delay_s": 0,
        "max_wait_s": 0,
        "reenable": False,
        "lock_default_min": 60,
        **asdict(get_profile("generic").power),
    }
    config = MockConfigEntry(
        domain=DOMAIN,
        title="Washer",
        data={CONF_SWITCH_ENTITY: PLUG_SWITCH, CONF_POWER_ENTITY: PLUG_POWER},
        options=options,
    )
    config.add_to_hass(hass)
    return config
