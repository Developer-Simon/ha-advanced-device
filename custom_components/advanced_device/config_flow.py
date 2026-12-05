"""Config flow for the Advanced Device integration."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_NAME
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_DELAY_S,
    CONF_HIDE_ORIGINAL,
    CONF_IDLE_S,
    CONF_LOCK_DEFAULT_MIN,
    CONF_MAX_WAIT_S,
    CONF_POWER_ENTITY,
    CONF_PRE_ACTION,
    CONF_PROFILE,
    CONF_PROTECTION,
    CONF_REENABLE,
    CONF_RUNNING_S,
    CONF_RUNNING_W,
    CONF_SMOOTHING_S,
    CONF_STANDBY_S,
    CONF_STANDBY_W,
    CONF_SWITCH_ENTITY,
    DEFAULT_LOCK_DEFAULT_MIN,
    DOMAIN,
)
from .core.profiles import PROFILES, get_profile


def _watts() -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(mode=NumberSelectorMode.BOX, min=0, step=0.1, unit_of_measurement="W")
    )


def _seconds() -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(mode=NumberSelectorMode.BOX, min=0, step=1, unit_of_measurement="s")
    )


def _minutes() -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(mode=NumberSelectorMode.BOX, min=0, step=1, unit_of_measurement="min")
    )


def _validate_power(user_input: Mapping[str, Any]) -> dict[str, str]:
    """Standby threshold must not exceed the running threshold."""
    if user_input[CONF_STANDBY_W] > user_input[CONF_RUNNING_W]:
        return {"base": "standby_above_running"}
    return {}


def _validate_protection(standby_w: float, user_input: Mapping[str, Any]) -> dict[str, str]:
    """The shutdown lock needs a standby threshold above zero."""
    if user_input.get(CONF_PROTECTION) and standby_w == 0:
        return {"base": "protection_needs_standby"}
    return {}


def _user_schema() -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_NAME): str,
            vol.Required(CONF_PROFILE, default="generic"): SelectSelector(
                SelectSelectorConfig(
                    options=list(PROFILES),
                    translation_key="profile",
                    mode=SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(CONF_SWITCH_ENTITY): EntitySelector(EntitySelectorConfig(domain="switch")),
            vol.Optional(CONF_POWER_ENTITY): EntitySelector(
                EntitySelectorConfig(domain="sensor", device_class="power")
            ),
            vol.Required(CONF_HIDE_ORIGINAL, default=True): BooleanSelector(),
        }
    )


def _power_schema(defaults: Mapping[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_STANDBY_W, default=defaults[CONF_STANDBY_W]): _watts(),
            vol.Required(CONF_STANDBY_S, default=defaults[CONF_STANDBY_S]): _seconds(),
            vol.Required(CONF_IDLE_S, default=defaults[CONF_IDLE_S]): _seconds(),
            vol.Required(CONF_RUNNING_W, default=defaults[CONF_RUNNING_W]): _watts(),
            vol.Required(CONF_RUNNING_S, default=defaults[CONF_RUNNING_S]): _seconds(),
            vol.Required(CONF_SMOOTHING_S, default=defaults[CONF_SMOOTHING_S]): _seconds(),
        }
    )


def _protection_schema(defaults: Mapping[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_PROTECTION, default=defaults[CONF_PROTECTION]): BooleanSelector(),
            vol.Optional(CONF_PRE_ACTION): EntitySelector(
                EntitySelectorConfig(domain=["script", "button", "input_button"])
            ),
            vol.Required(CONF_DELAY_S, default=defaults[CONF_DELAY_S]): _seconds(),
            vol.Required(CONF_MAX_WAIT_S, default=defaults[CONF_MAX_WAIT_S]): _seconds(),
            vol.Required(CONF_REENABLE, default=defaults[CONF_REENABLE]): BooleanSelector(),
            vol.Required(
                CONF_LOCK_DEFAULT_MIN, default=defaults[CONF_LOCK_DEFAULT_MIN]
            ): _minutes(),
        }
    )


class AdvancedDeviceConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Set up one Advanced Device entry per switch."""

    VERSION = 1

    def __init__(self) -> None:
        self._name = ""
        self._data: dict[str, Any] = {}
        self._options: dict[str, Any] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Step 1: name, profile, switch, optional power sensor."""
        if user_input is not None:
            await self.async_set_unique_id(user_input[CONF_SWITCH_ENTITY])
            self._abort_if_unique_id_configured()

            self._name = user_input[CONF_NAME]
            self._data = {CONF_SWITCH_ENTITY: user_input[CONF_SWITCH_ENTITY]}
            self._options = {
                CONF_PROFILE: user_input[CONF_PROFILE],
                CONF_HIDE_ORIGINAL: user_input[CONF_HIDE_ORIGINAL],
            }
            if user_input.get(CONF_POWER_ENTITY):
                self._data[CONF_POWER_ENTITY] = user_input[CONF_POWER_ENTITY]
                return await self.async_step_power()
            return self._create_entry()

        return self.async_show_form(step_id="user", data_schema=_user_schema())

    async def async_step_power(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Step 2 (only with a power sensor): thresholds, prefilled from the profile."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate_power(user_input)
            if not errors:
                self._options.update(user_input)
                return await self.async_step_protection()
            defaults: Mapping[str, Any] = user_input
        else:
            defaults = asdict(get_profile(self._options[CONF_PROFILE]).power)

        return self.async_show_form(
            step_id="power",
            data_schema=_power_schema(defaults),
            errors=errors,
        )

    async def async_step_protection(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Step 3 (only with a power sensor): shutdown lock."""
        errors: dict[str, str] = {}
        profile = get_profile(self._options[CONF_PROFILE])
        if user_input is not None:
            errors = _validate_protection(self._options[CONF_STANDBY_W], user_input)
            if not errors:
                self._options.update(user_input)
                return self._create_entry()
            defaults: Mapping[str, Any] = user_input
        else:
            defaults = {
                CONF_PROTECTION: profile.protection,
                CONF_DELAY_S: 0,
                CONF_MAX_WAIT_S: 0,
                CONF_REENABLE: False,
                CONF_LOCK_DEFAULT_MIN: DEFAULT_LOCK_DEFAULT_MIN,
            }

        return self.async_show_form(
            step_id="protection",
            data_schema=_protection_schema(defaults),
            errors=errors,
        )

    def _create_entry(self) -> config_entries.ConfigFlowResult:
        return self.async_create_entry(title=self._name, data=self._data, options=self._options)
