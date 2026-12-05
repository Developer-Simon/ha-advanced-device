"""Helpers that drive a plug cycle through the power sensor."""

from datetime import timedelta

from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

SWITCH = "switch.plug"
POWER = "sensor.plug_power"
PRICE = "sensor.price"


async def set_power(hass, freezer, watts: float, seconds: float, step: int = 10) -> None:
    """Report a power value every ``step`` seconds, so the smoother sees the time pass."""
    for _ in range(seconds // step):
        hass.states.async_set(POWER, str(watts), {"unit_of_measurement": "W"}, force_update=True)
        await hass.async_block_till_done()
        freezer.tick(timedelta(seconds=step))
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done()


async def run_cycle(hass, freezer) -> None:
    """Start a plug cycle and end it again with the generic profile."""
    hass.states.async_set(SWITCH, "on")
    await hass.async_block_till_done()
    await set_power(hass, freezer, 50, 40)
    await set_power(hass, freezer, 50, 120)
    await set_power(hass, freezer, 0, 300)
