"""Status, shutdown time, last cycle, cycle counter and operating hours sensors."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    EntityCategory,
    UnitOfEnergy,
    UnitOfTime,
)
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from .core.model import Status
from .entity import AdvancedDeviceEntity, expected_keys
from .runtime import AdvancedDeviceConfigEntry
from .washdata import MIRROR_SENSORS

_NUMERIC_MIRRORS = frozenset({"washdata_time_remaining", "washdata_progress"})


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AdvancedDeviceConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the sensors that the entry's data and options call for."""
    keys = expected_keys(entry)
    entities: list[SensorEntity] = []
    if "status" in keys:
        entities.append(AdvancedDeviceStatusSensor(entry))
    if "shutdown_at" in keys:
        entities.append(AdvancedDeviceShutdownAtSensor(entry))
    if "last_cycle_duration" in keys:
        entities.append(AdvancedDeviceLastCycleDurationSensor(entry))
    if "last_cycle_energy" in keys:
        entities.append(AdvancedDeviceLastCycleEnergySensor(entry))
    if "last_cycle_cost" in keys:
        entities.append(AdvancedDeviceLastCycleCostSensor(entry, hass.config.currency))
    if "last_cycle_end" in keys:
        entities.append(AdvancedDeviceLastCycleEndSensor(entry))
    if "cycles" in keys:
        entities.append(AdvancedDeviceCyclesSensor(entry))
    entities.append(AdvancedDeviceOneTimeLockUntilSensor(entry))
    if "operating_hours" in keys:
        entities.append(AdvancedDeviceOperatingHoursSensor(entry))
    if "operating_hours_since_maintenance" in keys:
        entities.append(AdvancedDeviceOperatingHoursSinceMaintenanceSensor(entry))
    link = entry.runtime_data.washdata
    if link is not None:
        for key, source_key in MIRROR_SENSORS.items():
            source = link.entity_ids.get(source_key)
            if key in keys and source is not None:
                entities.append(AdvancedDeviceWashDataSensor(entry, key, source))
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


class AdvancedDeviceLastCycleDurationSensor(AdvancedDeviceEntity, SensorEntity):
    """Duration of the last finished cycle."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_suggested_unit_of_measurement = UnitOfTime.MINUTES

    def __init__(self, entry: AdvancedDeviceConfigEntry) -> None:
        super().__init__(entry, "last_cycle_duration")

    @property
    def native_value(self) -> float | None:
        return self._runtime.machine.last_cycle_duration_s


class AdvancedDeviceLastCycleEnergySensor(AdvancedDeviceEntity, SensorEntity):
    """Energy used by the last finished cycle."""

    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_suggested_display_precision = 3

    def __init__(self, entry: AdvancedDeviceConfigEntry) -> None:
        super().__init__(entry, "last_cycle_energy")

    @property
    def native_value(self) -> float | None:
        return self._runtime.machine.last_cycle_energy_kwh


class AdvancedDeviceLastCycleCostSensor(AdvancedDeviceEntity, SensorEntity):
    """Cost of the last finished cycle, when a price sensor is configured."""

    _attr_device_class = SensorDeviceClass.MONETARY

    def __init__(self, entry: AdvancedDeviceConfigEntry, currency: str) -> None:
        super().__init__(entry, "last_cycle_cost")
        self._attr_native_unit_of_measurement = currency

    @property
    def native_value(self) -> float | None:
        return self._runtime.machine.last_cycle_cost


class AdvancedDeviceLastCycleEndSensor(AdvancedDeviceEntity, SensorEntity):
    """Time at which the last finished cycle ended."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, entry: AdvancedDeviceConfigEntry) -> None:
        super().__init__(entry, "last_cycle_end")

    @property
    def native_value(self) -> datetime | None:
        end = self._runtime.machine.last_cycle_end
        return None if end is None else dt_util.utc_from_timestamp(end)


class AdvancedDeviceCyclesSensor(AdvancedDeviceEntity, SensorEntity):
    """Number of finished cycles."""

    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, entry: AdvancedDeviceConfigEntry) -> None:
        super().__init__(entry, "cycles")

    @property
    def native_value(self) -> int:
        return self._runtime.machine.cycles_total


class AdvancedDeviceOneTimeLockUntilSensor(AdvancedDeviceEntity, SensorEntity):
    """Time at which the one-time lock expires; empty when inactive or without expiry."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, entry: AdvancedDeviceConfigEntry) -> None:
        super().__init__(entry, "one_time_lock_until")

    @property
    def native_value(self) -> datetime | None:
        machine = self._runtime.machine
        if not machine.lock_active or not machine.lock_until:
            return None
        return dt_util.utc_from_timestamp(machine.lock_until)


class AdvancedDeviceOperatingHoursSensor(AdvancedDeviceEntity, SensorEntity):
    """Total operating hours, counted while the device is running."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.TOTAL_INCREASING

    def __init__(self, entry: AdvancedDeviceConfigEntry) -> None:
        super().__init__(entry, "operating_hours")

    @property
    def native_value(self) -> float:
        return round(self._runtime.machine.operating_s_total / 3600, 2)


class AdvancedDeviceOperatingHoursSinceMaintenanceSensor(AdvancedDeviceEntity, SensorEntity):
    """Operating hours since the last maintenance reset."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: AdvancedDeviceConfigEntry) -> None:
        super().__init__(entry, "operating_hours_since_maintenance")

    @property
    def native_value(self) -> float:
        return round(self._runtime.machine.operating_s_since_maintenance / 3600, 2)


class AdvancedDeviceWashDataSensor(AdvancedDeviceEntity, SensorEntity):
    """Mirror of a WashData sensor: state, unit and device class follow the source."""

    def __init__(self, entry: AdvancedDeviceConfigEntry, key: str, source_entity_id: str) -> None:
        super().__init__(entry, key)
        self._source = source_entity_id
        self._numeric = key in _NUMERIC_MIRRORS
        if self._numeric:
            self._attr_state_class = SensorStateClass.MEASUREMENT

    def _source_state(self) -> State | None:
        return self.hass.states.get(self._source)

    @property
    def native_unit_of_measurement(self) -> str | None:
        source = self._source_state()
        return None if source is None else source.attributes.get("unit_of_measurement")

    @property
    def device_class(self) -> str | None:
        source = self._source_state()
        device_class = None if source is None else source.attributes.get("device_class")
        # WashData's program enum has dynamic options that cannot be mirrored.
        return None if device_class == SensorDeviceClass.ENUM else device_class

    @property
    def native_value(self) -> str | float | None:
        source = self._source_state()
        if source is None or source.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        if not self._numeric:
            return source.state
        try:
            return float(source.state)
        except ValueError:
            return None

    async def async_added_to_hass(self) -> None:
        """Refresh the mirror whenever the WashData entity changes."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_track_state_change_event(self.hass, [self._source], self._on_source_change)
        )

    @callback
    def _on_source_change(self, _event: Event[EventStateChangedData]) -> None:
        self.async_write_ha_state()
