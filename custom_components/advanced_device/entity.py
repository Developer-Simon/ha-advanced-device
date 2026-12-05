"""Base entity for Advanced Device platforms."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .runtime import AdvancedDeviceConfigEntry


def unique_id(entry: AdvancedDeviceConfigEntry, key: str) -> str:
    """Return the unique id for entity ``key`` of ``entry``."""
    return f"{entry.entry_id}_{key}"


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
