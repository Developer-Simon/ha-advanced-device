"""Main switch and shutdown lock switch."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_ICONS, CONF_PROFILE, CONF_SWITCH_ENTITY, DOMAIN
from .core.profiles import get_profile
from .entity import AdvancedDeviceEntity, expected_keys
from .runtime import AdvancedDeviceConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AdvancedDeviceConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the main switch, and the shutdown lock when a power sensor exists."""
    keys = expected_keys(entry)
    entities: list[SwitchEntity] = [
        AdvancedDeviceMainSwitch(entry),
        AdvancedDeviceOneTimeLockSwitch(entry),
    ]
    if "protection" in keys:
        entities.append(AdvancedDeviceProtectionSwitch(entry))
    async_add_entities(entities)


class AdvancedDeviceMainSwitch(AdvancedDeviceEntity, SwitchEntity):
    """Switches the plug and reflects its state; off may be delayed by the machine."""

    _attr_name = None

    def __init__(self, entry: AdvancedDeviceConfigEntry) -> None:
        super().__init__(entry, "main")
        self._switch_entity_id: str = entry.data[CONF_SWITCH_ENTITY]

    @property
    def is_on(self) -> bool:
        state = self.hass.states.get(self._switch_entity_id)
        return state is not None and state.state == STATE_ON

    @property
    def available(self) -> bool:
        state = self.hass.states.get(self._switch_entity_id)
        return (
            super().available
            and state is not None
            and state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)
        )

    @property
    def icon(self) -> str | None:
        status = self._runtime.machine.status
        custom = self._entry.options.get(CONF_ICONS, {}).get(str(status))
        if custom:
            return custom
        profile = get_profile(self._entry.options.get(CONF_PROFILE, "generic"))
        return profile.icons.get(status, "mdi:power-plug")

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._runtime.async_turn_on()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._runtime.async_turn_off()


class AdvancedDeviceOneTimeLockSwitch(AdvancedDeviceEntity, SwitchEntity):
    """Blocks the next switch-off command once; expires after the default or a set time."""

    def __init__(self, entry: AdvancedDeviceConfigEntry) -> None:
        super().__init__(entry, "one_time_lock")

    @property
    def is_on(self) -> bool:
        return self._runtime.machine.lock_active

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._runtime.async_lock_once(None)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._runtime.async_unlock_once()


class AdvancedDeviceProtectionSwitch(AdvancedDeviceEntity, SwitchEntity):
    """Shutdown lock: blocks switching off while the device is running."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry: AdvancedDeviceConfigEntry) -> None:
        super().__init__(entry, "protection")

    @property
    def is_on(self) -> bool:
        return self._runtime.machine.protection

    async def async_turn_on(self, **kwargs: Any) -> None:
        try:
            self._runtime.set_protection(True)
        except ValueError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="protection_needs_standby"
            ) from err

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._runtime.set_protection(False)
