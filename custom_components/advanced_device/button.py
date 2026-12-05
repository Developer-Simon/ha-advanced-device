"""Force-off and maintenance reset buttons."""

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
    """Add the force-off button always, and the maintenance reset when an interval is set."""
    entities: list[ButtonEntity] = [AdvancedDeviceForceOffButton(entry)]
    if "reset_maintenance" in expected_keys(entry):
        entities.append(AdvancedDeviceResetMaintenanceButton(entry))
    async_add_entities(entities)


class AdvancedDeviceForceOffButton(AdvancedDeviceEntity, ButtonEntity):
    """Switches the plug off now, ignoring and clearing a one-time lock."""

    def __init__(self, entry: AdvancedDeviceConfigEntry) -> None:
        super().__init__(entry, "force_off")

    async def async_press(self) -> None:
        await self._runtime.async_force_off()


class AdvancedDeviceResetMaintenanceButton(AdvancedDeviceEntity, ButtonEntity):
    """Restarts the operating-hours count since maintenance."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry: AdvancedDeviceConfigEntry) -> None:
        super().__init__(entry, "reset_maintenance")

    async def async_press(self) -> None:
        self._runtime.reset_maintenance()
