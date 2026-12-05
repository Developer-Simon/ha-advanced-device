"""Device triggers: cycle events, shutdown blocked and status changes."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.device_automation import DEVICE_TRIGGER_BASE_SCHEMA
from homeassistant.components.homeassistant.triggers import event as event_trigger
from homeassistant.components.homeassistant.triggers import state as state_trigger
from homeassistant.const import (
    CONF_DEVICE_ID,
    CONF_DOMAIN,
    CONF_ENTITY_ID,
    CONF_PLATFORM,
    CONF_TYPE,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.trigger import TriggerActionType, TriggerInfo
from homeassistant.helpers.typing import ConfigType

from .const import CONF_POWER_ENTITY, DOMAIN
from .core.model import Status
from .runtime import AdvancedDeviceConfigEntry

CONF_TO = "to"

TRIGGER_CYCLE_STARTED = "cycle_started"
TRIGGER_CYCLE_FINISHED = "cycle_finished"
TRIGGER_SHUTDOWN_BLOCKED = "shutdown_blocked"
TRIGGER_STATUS_CHANGED = "status_changed"

EVENT_TRIGGER_TYPES = (TRIGGER_CYCLE_STARTED, TRIGGER_CYCLE_FINISHED, TRIGGER_SHUTDOWN_BLOCKED)
TRIGGER_TYPES = (*EVENT_TRIGGER_TYPES, TRIGGER_STATUS_CHANGED)
STATUS_VALUES = [status.value for status in Status]

TRIGGER_SCHEMA = DEVICE_TRIGGER_BASE_SCHEMA.extend(
    {
        vol.Required(CONF_TYPE): vol.In(TRIGGER_TYPES),
        vol.Optional(CONF_ENTITY_ID): cv.entity_id,
        vol.Optional(CONF_TO): vol.In(STATUS_VALUES),
    }
)


def _entry_for_device(hass: HomeAssistant, device_id: str) -> AdvancedDeviceConfigEntry | None:
    device = dr.async_get(hass).async_get(device_id)
    if device is None:
        return None
    for domain, entry_id in device.identifiers:
        if domain == DOMAIN:
            return hass.config_entries.async_get_entry(entry_id)
    return None


def _status_entity_id(hass: HomeAssistant, entry_id: str) -> str | None:
    return er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry_id}_status")


async def async_get_triggers(hass: HomeAssistant, device_id: str) -> list[dict[str, Any]]:
    """List the triggers of an Advanced Device device."""
    entry = _entry_for_device(hass, device_id)
    if entry is None:
        return []

    types: list[str] = [TRIGGER_SHUTDOWN_BLOCKED, TRIGGER_STATUS_CHANGED]
    if entry.data.get(CONF_POWER_ENTITY):
        types = [TRIGGER_CYCLE_STARTED, TRIGGER_CYCLE_FINISHED, *types]
    # WashData cycle triggers are added here in Task 17 (CONF_WASHDATA_ENTRY).

    triggers: list[dict[str, Any]] = []
    for trigger_type in types:
        trigger: dict[str, Any] = {
            CONF_PLATFORM: "device",
            CONF_DOMAIN: DOMAIN,
            CONF_DEVICE_ID: device_id,
            CONF_TYPE: trigger_type,
        }
        if trigger_type == TRIGGER_STATUS_CHANGED:
            entity_id = _status_entity_id(hass, entry.entry_id)
            if entity_id is None:
                continue
            trigger[CONF_ENTITY_ID] = entity_id
        triggers.append(trigger)
    return triggers


async def async_attach_trigger(
    hass: HomeAssistant,
    config: ConfigType,
    action: TriggerActionType,
    trigger_info: TriggerInfo,
) -> Any:
    """Attach a trigger: events for cycles and shutdown blocks, state for status changes."""
    trigger_type = config[CONF_TYPE]
    if trigger_type in EVENT_TRIGGER_TYPES:
        event_config = {
            event_trigger.CONF_PLATFORM: "event",
            event_trigger.CONF_EVENT_TYPE: [f"{DOMAIN}_{trigger_type}"],
            event_trigger.CONF_EVENT_DATA: {"device_id": config[CONF_DEVICE_ID]},
        }
        return await event_trigger.async_attach_trigger(
            hass, event_config, action, trigger_info, platform_type="device"
        )

    entity_id = config.get(CONF_ENTITY_ID)
    if entity_id is None:
        entry = _entry_for_device(hass, config[CONF_DEVICE_ID])
        entity_id = None if entry is None else _status_entity_id(hass, entry.entry_id)
    state_config: dict[str, Any] = {
        state_trigger.CONF_PLATFORM: "state",
        state_trigger.CONF_ENTITY_ID: entity_id,
    }
    if config.get(CONF_TO) is not None:
        state_config[state_trigger.CONF_TO] = config[CONF_TO]
    return await state_trigger.async_attach_trigger(
        hass, state_config, action, trigger_info, platform_type="device"
    )


async def async_get_trigger_capabilities(
    hass: HomeAssistant, config: ConfigType
) -> dict[str, vol.Schema]:
    """Return the extra field for status changes: the status to change to."""
    if config[CONF_TYPE] != TRIGGER_STATUS_CHANGED:
        return {}
    return {
        "extra_fields": vol.Schema({vol.Optional(CONF_TO): vol.In(STATUS_VALUES)}),
    }
