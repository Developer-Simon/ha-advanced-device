"""Base entity for Advanced Device platforms."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import (
    CONF_MAINTENANCE_H,
    CONF_POWER_ENTITY,
    CONF_PRICE_ENTITY,
    CONF_WASHDATA_ENTRY,
    DOMAIN,
)
from .runtime import AdvancedDeviceConfigEntry


def unique_id(entry: AdvancedDeviceConfigEntry, key: str) -> str:
    """Return the unique id for entity ``key`` of ``entry``."""
    return f"{entry.entry_id}_{key}"


def expected_keys(entry: AdvancedDeviceConfigEntry) -> set[str]:
    """Return the keys of all entities this entry should have, given its data and options."""
    keys = {"main", "status", "one_time_lock", "one_time_lock_until", "force_off"}
    if entry.data.get(CONF_POWER_ENTITY):
        keys |= {
            "protection",
            "shutdown_at",
            "running",
            "problem",
            "last_cycle_duration",
            "last_cycle_energy",
            "last_cycle_end",
            "cycles",
        }
        if entry.options.get(CONF_PRICE_ENTITY):
            keys.add("last_cycle_cost")
    keys |= {"operating_hours", "operating_hours_since_maintenance"}
    if entry.options.get(CONF_WASHDATA_ENTRY):
        keys |= {"washdata_program", "washdata_time_remaining", "washdata_progress"}
    if float(entry.options.get(CONF_MAINTENANCE_H, 0)) > 0:
        keys |= {"maintenance_due", "reset_maintenance"}
    return keys


class AdvancedDeviceEntity(Entity):
    """Entity attached to the integration's device; refreshed on runtime signals."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: AdvancedDeviceConfigEntry, key: str) -> None:
        self._entry = entry
        self._runtime = entry.runtime_data
        self._attr_unique_id = unique_id(entry, key)
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})

    async def async_added_to_hass(self) -> None:
        """Refresh the state whenever the runtime reports a change."""
        self.async_on_remove(
            async_dispatcher_connect(self.hass, self._runtime.signal, self.async_write_ha_state)
        )
