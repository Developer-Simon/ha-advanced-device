"""Maintenance reset button."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import AdvancedDeviceEntity, expected_keys
from .runtime import AdvancedDeviceConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AdvancedDeviceConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the maintenance reset button when a maintenance interval is set."""
    if "reset_maintenance" in expected_keys(entry):
        async_add_entities([AdvancedDeviceResetMaintenanceButton(entry)])


class AdvancedDeviceResetMaintenanceButton(AdvancedDeviceEntity, ButtonEntity):
    """Restarts the operating-hours count since maintenance."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry: AdvancedDeviceConfigEntry) -> None:
        super().__init__(entry, "reset_maintenance")

    async def async_press(self) -> None:
        self._runtime.reset_maintenance()
