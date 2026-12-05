"""Advanced Device integration for Home Assistant."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store

from .const import (
    CONF_HIDE_ORIGINAL,
    CONF_PROFILE,
    CONF_SWITCH_ENTITY,
    DOMAIN,
)
from .runtime import AdvancedDeviceConfigEntry, AdvancedDeviceRuntime

PLATFORMS: list[Platform] = [Platform.SWITCH, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: AdvancedDeviceConfigEntry) -> bool:
    """Set up Advanced Device from a config entry."""
    _async_setup_device(hass, entry)
    _async_apply_hide(hass, entry)

    runtime = AdvancedDeviceRuntime(hass, entry)
    entry.runtime_data = runtime
    await runtime.async_start()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AdvancedDeviceConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.async_stop()
    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: AdvancedDeviceConfigEntry) -> None:
    """Show the original switch again, unless the user hid it themselves."""
    ent_reg = er.async_get(hass)
    switch = entry.data[CONF_SWITCH_ENTITY]
    reg_entry = ent_reg.async_get(switch)
    if reg_entry is not None and reg_entry.hidden_by == er.RegistryEntryHider.INTEGRATION:
        ent_reg.async_update_entity(switch, hidden_by=None)
    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_remove()


def _async_setup_device(hass: HomeAssistant, entry: AdvancedDeviceConfigEntry) -> None:
    """Create the integration device, linked to the plug device and its area."""
    dev_reg = dr.async_get(hass)
    ent_reg = er.async_get(hass)
    identifier = (DOMAIN, entry.entry_id)

    plug_device = None
    reg_entry = ent_reg.async_get(entry.data[CONF_SWITCH_ENTITY])
    if reg_entry is not None and reg_entry.device_id is not None:
        plug_device = dev_reg.async_get(reg_entry.device_id)
    via_device = None
    if plug_device is not None and plug_device.identifiers:
        via_device = sorted(plug_device.identifiers)[0]

    is_new = dev_reg.async_get_device(identifiers={identifier}) is None
    device = dev_reg.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={identifier},
        name=entry.title,
        manufacturer="Advanced Device",
        model=entry.options.get(CONF_PROFILE, "generic"),
        via_device=via_device,
    )
    if is_new and plug_device is not None and plug_device.area_id is not None:
        dev_reg.async_update_device(device.id, area_id=plug_device.area_id)


def _async_apply_hide(hass: HomeAssistant, entry: AdvancedDeviceConfigEntry) -> None:
    """Hide the original switch if requested; only touch entries we hid ourselves."""
    ent_reg = er.async_get(hass)
    switch = entry.data[CONF_SWITCH_ENTITY]
    reg_entry = ent_reg.async_get(switch)
    if reg_entry is None:
        return
    if entry.options.get(CONF_HIDE_ORIGINAL, True):
        if reg_entry.hidden_by is None:
            ent_reg.async_update_entity(switch, hidden_by=er.RegistryEntryHider.INTEGRATION)
    elif reg_entry.hidden_by == er.RegistryEntryHider.INTEGRATION:
        ent_reg.async_update_entity(switch, hidden_by=None)
