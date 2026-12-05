"""Status and shutdown time sensors."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import CONF_POWER_ENTITY
from .core.model import Status
from .entity import AdvancedDeviceEntity
from .runtime import AdvancedDeviceConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AdvancedDeviceConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the status sensor, and the shutdown time sensor when a power sensor exists."""
    entities: list[SensorEntity] = [AdvancedDeviceStatusSensor(entry)]
    if entry.data.get(CONF_POWER_ENTITY):
        entities.append(AdvancedDeviceShutdownAtSensor(entry))
    async_add_entities(entities)


class AdvancedDeviceStatusSensor(AdvancedDeviceEntity, SensorEntity):
    """Current machine status as an enum."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [status.value for status in Status]

    def __init__(self, entry: AdvancedDeviceConfigEntry) -> None:
        super().__init__(entry, "status")

    @property
    def native_value(self) -> str:
        return self._runtime.machine.status.value


class AdvancedDeviceShutdownAtSensor(AdvancedDeviceEntity, SensorEntity):
    """Time at which a pending shutdown will switch the plug off."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, entry: AdvancedDeviceConfigEntry) -> None:
        super().__init__(entry, "shutdown_at")

    @property
    def native_value(self) -> object:
        shutdown_at = self._runtime.machine.shutdown_at
        if shutdown_at is None:
            return None
        return dt_util.utc_from_timestamp(shutdown_at)
