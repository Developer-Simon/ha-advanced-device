"""Advanced Device integration for Home Assistant."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store

from .const import (
    CONF_HIDE_ORIGINAL,
    CONF_PROFILE,
    CONF_SWITCH_ENTITY,
    DOMAIN,
)
from .entity import expected_keys
from .runtime import AdvancedDeviceConfigEntry, AdvancedDeviceRuntime
from .services import async_register_services

PLATFORMS: list[Platform] = [
    Platform.SWITCH,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register the integration's actions."""
    async_register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: AdvancedDeviceConfigEntry) -> bool:
    """Set up Advanced Device from a config entry."""
    _async_setup_device(hass, entry)
    _async_apply_hide(hass, entry)

    runtime = AdvancedDeviceRuntime(hass, entry)
    entry.runtime_data = runtime
    await runtime.async_start()
    _async_remove_stale_entities(hass, entry)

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
    ir.async_delete_issue(hass, DOMAIN, f"washdata_missing_{entry.entry_id}")
    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_remove()


def _async_remove_stale_entities(hass: HomeAssistant, entry: AdvancedDeviceConfigEntry) -> None:
    """Remove entities of this entry that its current data and options no longer create."""
    ent_reg = er.async_get(hass)
    prefix = f"{entry.entry_id}_"
    keys = expected_keys(entry)
    for reg_entry in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
        if not reg_entry.unique_id.startswith(prefix):
            continue
        if reg_entry.unique_id[len(prefix) :] not in keys:
            ent_reg.async_remove(reg_entry.entity_id)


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
