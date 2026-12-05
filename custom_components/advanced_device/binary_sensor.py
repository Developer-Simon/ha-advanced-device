"""Running, problem and maintenance binary sensors."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import AdvancedDeviceEntity, expected_keys
from .runtime import AdvancedDeviceConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AdvancedDeviceConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the binary sensors that the entry's data and options call for."""
    keys = expected_keys(entry)
    entities: list[BinarySensorEntity] = []
    if "running" in keys:
        entities.append(AdvancedDeviceRunningSensor(entry))
    if "problem" in keys:
        entities.append(AdvancedDeviceProblemSensor(entry))
    if "maintenance_due" in keys:
        entities.append(AdvancedDeviceMaintenanceDueSensor(entry))
    async_add_entities(entities)


class AdvancedDeviceRunningSensor(AdvancedDeviceEntity, BinarySensorEntity):
    """On while a cycle is active."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, entry: AdvancedDeviceConfigEntry) -> None:
        super().__init__(entry, "running")

    @property
    def is_on(self) -> bool:
        return self._runtime.machine.cycle_active


class AdvancedDeviceProblemSensor(AdvancedDeviceEntity, BinarySensorEntity):
    """On while the machine reports a problem; the reasons are listed as attribute."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, entry: AdvancedDeviceConfigEntry) -> None:
        super().__init__(entry, "problem")

    @property
    def is_on(self) -> bool:
        return bool(self._runtime.machine.problems)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"reasons": sorted(self._runtime.machine.problems)}


class AdvancedDeviceMaintenanceDueSensor(AdvancedDeviceEntity, BinarySensorEntity):
    """On when the operating hours since maintenance reach the interval."""

    def __init__(self, entry: AdvancedDeviceConfigEntry) -> None:
        super().__init__(entry, "maintenance_due")

    @property
    def is_on(self) -> bool:
        return self._runtime.machine.maintenance_due
