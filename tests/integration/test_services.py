"""Actions of the integration: registration and device resolution."""

import pytest
import voluptuous as vol
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr

from custom_components.advanced_device.const import DOMAIN


async def test_actions_registered(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.services.has_service(DOMAIN, "force_off")
    assert hass.services.has_service(DOMAIN, "lock_shutdown")
    assert hass.services.has_service(DOMAIN, "unlock_shutdown")


async def test_service_unknown_device(hass, entry, plug_device):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    own = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, entry.entry_id)})

    for bad_id in ("does-not-exist", plug_device.id):
        with pytest.raises(ServiceValidationError) as err:
            await hass.services.async_call(
                DOMAIN, "force_off", {"device_id": [own.id, bad_id]}, blocking=True
            )
        assert err.value.translation_key == "unknown_device"
        assert err.value.translation_placeholders == {"device_id": bad_id}
    assert entry.runtime_data.machine.lock_active is False


async def test_lock_duration_must_be_positive(hass, entry, plug_device):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    own = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, entry.entry_id)})
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(
            DOMAIN, "lock_shutdown", {"device_id": [own.id], "duration": -5}, blocking=True
        )
    assert entry.runtime_data.machine.lock_active is False
