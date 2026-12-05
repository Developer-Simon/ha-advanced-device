"""Actions of the Advanced Device integration: force off, lock and unlock the shutdown."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN
from .runtime import AdvancedDeviceRuntime

SERVICE_FORCE_OFF = "force_off"
SERVICE_LOCK_SHUTDOWN = "lock_shutdown"
SERVICE_UNLOCK_SHUTDOWN = "unlock_shutdown"

ATTR_DEVICE_ID = "device_id"
ATTR_DURATION = "duration"

_DEVICE_SCHEMA = vol.Schema({vol.Required(ATTR_DEVICE_ID): vol.All(cv.ensure_list, [cv.string])})
_LOCK_SCHEMA = _DEVICE_SCHEMA.extend({vol.Optional(ATTR_DURATION): cv.positive_time_period})


def _runtimes_for(hass: HomeAssistant, device_ids: list[str]) -> list[AdvancedDeviceRuntime]:
    """Resolve all device ids to loaded runtimes, or raise before anything is changed."""
    dev_reg = dr.async_get(hass)
    runtimes: list[AdvancedDeviceRuntime] = []
    for device_id in device_ids:
        device = dev_reg.async_get(device_id)
        entry = None
        if device is not None:
            for domain, entry_id in device.identifiers:
                if domain == DOMAIN:
                    entry = hass.config_entries.async_get_entry(entry_id)
                    break
        if entry is None or entry.state is not ConfigEntryState.LOADED:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_device",
                translation_placeholders={"device_id": device_id},
            )
        runtimes.append(entry.runtime_data)
    return runtimes


async def _async_force_off(call: ServiceCall) -> None:
    for runtime in _runtimes_for(call.hass, call.data[ATTR_DEVICE_ID]):
        await runtime.async_force_off()


async def _async_lock_shutdown(call: ServiceCall) -> None:
    duration = call.data.get(ATTR_DURATION)
    seconds = None if duration is None else duration.total_seconds()
    for runtime in _runtimes_for(call.hass, call.data[ATTR_DEVICE_ID]):
        await runtime.async_lock_once(seconds)


async def _async_unlock_shutdown(call: ServiceCall) -> None:
    for runtime in _runtimes_for(call.hass, call.data[ATTR_DEVICE_ID]):
        await runtime.async_unlock_once()


def async_register_services(hass: HomeAssistant) -> None:
    """Register the integration's actions."""
    hass.services.async_register(DOMAIN, SERVICE_FORCE_OFF, _async_force_off, schema=_DEVICE_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_LOCK_SHUTDOWN, _async_lock_shutdown, schema=_LOCK_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_UNLOCK_SHUTDOWN, _async_unlock_shutdown, schema=_DEVICE_SCHEMA
    )
