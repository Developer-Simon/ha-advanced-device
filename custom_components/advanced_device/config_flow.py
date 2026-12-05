"""Config flow for the Advanced Device integration."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (
    BooleanSelector,
    EntitySelector,
    EntitySelectorConfig,
    IconSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_APPLY_PROFILE,
    CONF_AUTO_OFF_MIN,
    CONF_DELAY_S,
    CONF_HIDE_ORIGINAL,
    CONF_ICONS,
    CONF_IDLE_S,
    CONF_LOCK_DEFAULT_MIN,
    CONF_MAINTENANCE_H,
    CONF_MAX_CYCLE_MIN,
    CONF_MAX_WAIT_S,
    CONF_POWER_ENTITY,
    CONF_PRE_ACTION,
    CONF_PRICE_ENTITY,
    CONF_PROFILE,
    CONF_PROTECTION,
    CONF_REENABLE,
    CONF_RUNNING_S,
    CONF_RUNNING_W,
    CONF_SMOOTHING_S,
    CONF_STANDBY_S,
    CONF_STANDBY_W,
    CONF_SWITCH_ENTITY,
    CONF_WASHDATA_ENTRY,
    DEFAULT_LOCK_DEFAULT_MIN,
    DOMAIN,
)
from .core.model import Status
from .core.profiles import PROFILES, Profile, get_profile
from .washdata import WASHDATA_DOMAIN

WASHDATA_NONE = "none"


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


def _hours() -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(mode=NumberSelectorMode.BOX, min=0, step=1, unit_of_measurement="h")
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
            vol.Optional(
                CONF_PRE_ACTION,
                description={"suggested_value": defaults.get(CONF_PRE_ACTION)},
            ): EntitySelector(EntitySelectorConfig(domain=["script", "button", "input_button"])),
            vol.Required(CONF_DELAY_S, default=defaults[CONF_DELAY_S]): _seconds(),
            vol.Required(CONF_MAX_WAIT_S, default=defaults[CONF_MAX_WAIT_S]): _seconds(),
            vol.Required(CONF_REENABLE, default=defaults[CONF_REENABLE]): BooleanSelector(),
            vol.Required(
                CONF_LOCK_DEFAULT_MIN, default=defaults[CONF_LOCK_DEFAULT_MIN]
            ): _minutes(),
        }
    )


def _icon_defaults(stored: Mapping[str, str], profile: Profile) -> dict[str, str]:
    """Icon per status: the stored value first, then the profile icon."""
    return {status.value: stored.get(status.value, profile.icons[status]) for status in Status}


def _washdata_choices(hass: HomeAssistant) -> list[dict[str, str]]:
    """Known ha_washdata entries as select options; empty when WashData is not installed."""
    return [
        {"value": entry.entry_id, "label": entry.title}
        for entry in hass.config_entries.async_entries(WASHDATA_DOMAIN)
    ]


def _extras_schema(
    defaults: Mapping[str, Any],
    *,
    has_power: bool,
    washdata_choices: list[dict[str, str]],
) -> vol.Schema:
    fields: dict[Any, Any] = {}
    if has_power:
        fields[
            vol.Optional(
                CONF_PRICE_ENTITY,
                description={"suggested_value": defaults.get(CONF_PRICE_ENTITY)},
            )
        ] = EntitySelector(EntitySelectorConfig(domain=["sensor", "input_number"]))
        fields[vol.Required(CONF_AUTO_OFF_MIN, default=defaults[CONF_AUTO_OFF_MIN])] = _minutes()
        fields[vol.Required(CONF_MAX_CYCLE_MIN, default=defaults[CONF_MAX_CYCLE_MIN])] = _minutes()
    if washdata_choices:
        fields[
            vol.Optional(
                CONF_WASHDATA_ENTRY,
                description={"suggested_value": defaults.get(CONF_WASHDATA_ENTRY) or WASHDATA_NONE},
            )
        ] = SelectSelector(
            SelectSelectorConfig(
                options=[{"value": WASHDATA_NONE, "label": "None"}, *washdata_choices],
                mode=SelectSelectorMode.DROPDOWN,
            )
        )
    fields[vol.Required(CONF_MAINTENANCE_H, default=defaults[CONF_MAINTENANCE_H])] = _hours()
    for status in Status:
        fields[vol.Required(f"icon_{status.value}", default=defaults[CONF_ICONS][status.value])] = (
            IconSelector()
        )
    return vol.Schema(fields)


def _drop_stale_washdata(hass: HomeAssistant, options: dict[str, Any]) -> None:
    """Forget a WashData link whose config entry no longer exists."""
    link = options.get(CONF_WASHDATA_ENTRY)
    if link and hass.config_entries.async_get_entry(link) is None:
        options.pop(CONF_WASHDATA_ENTRY, None)


def _unhide_switch(hass: HomeAssistant, switch: str) -> None:
    """Show a switch that this integration hid; a switch the user hid stays hidden."""
    ent_reg = er.async_get(hass)
    reg_entry = ent_reg.async_get(switch)
    if reg_entry is not None and reg_entry.hidden_by == er.RegistryEntryHider.INTEGRATION:
        ent_reg.async_update_entity(switch, hidden_by=None)


def _store_extras(
    options: dict[str, Any],
    user_input: Mapping[str, Any],
    has_power: bool,
    has_washdata: bool,
) -> None:
    """Write the extras form into options. The icon_* form keys are not stored.

    The WashData link is only changed when the field was shown; without any
    WashData entry the stored link is kept.
    """
    options[CONF_ICONS] = {status.value: user_input[f"icon_{status.value}"] for status in Status}
    options[CONF_MAINTENANCE_H] = user_input[CONF_MAINTENANCE_H]
    if has_power:
        options.pop(CONF_PRICE_ENTITY, None)
        if user_input.get(CONF_PRICE_ENTITY):
            options[CONF_PRICE_ENTITY] = user_input[CONF_PRICE_ENTITY]
        options[CONF_AUTO_OFF_MIN] = user_input[CONF_AUTO_OFF_MIN]
        options[CONF_MAX_CYCLE_MIN] = user_input[CONF_MAX_CYCLE_MIN]
    if has_washdata:
        options.pop(CONF_WASHDATA_ENTRY, None)
        washdata_entry = user_input.get(CONF_WASHDATA_ENTRY)
        if washdata_entry and washdata_entry != WASHDATA_NONE:
            options[CONF_WASHDATA_ENTRY] = washdata_entry


_POWER_KEYS = (
    CONF_STANDBY_W,
    CONF_STANDBY_S,
    CONF_IDLE_S,
    CONF_RUNNING_W,
    CONF_RUNNING_S,
    CONF_SMOOTHING_S,
)


def _options_init_schema(defaults: Mapping[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_PROFILE, default=defaults[CONF_PROFILE]): SelectSelector(
                SelectSelectorConfig(
                    options=list(PROFILES),
                    translation_key="profile",
                    mode=SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(CONF_APPLY_PROFILE, default=False): BooleanSelector(),
            vol.Required(
                CONF_HIDE_ORIGINAL, default=defaults[CONF_HIDE_ORIGINAL]
            ): BooleanSelector(),
        }
    )


def _reconfigure_schema(defaults: Mapping[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_SWITCH_ENTITY, default=defaults[CONF_SWITCH_ENTITY]): EntitySelector(
                EntitySelectorConfig(domain="switch")
            ),
            vol.Optional(
                CONF_POWER_ENTITY,
                description={"suggested_value": defaults.get(CONF_POWER_ENTITY)},
            ): EntitySelector(EntitySelectorConfig(domain="sensor", device_class="power")),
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
            return await self.async_step_extras()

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
                return await self.async_step_extras()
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

    async def async_step_extras(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Last step: price, auto-off, max cycle, maintenance and icons."""
        has_power = bool(self._data.get(CONF_POWER_ENTITY))
        washdata = _washdata_choices(self.hass)
        if user_input is not None:
            _store_extras(self._options, user_input, has_power, bool(washdata))
            return self._create_entry()

        profile = get_profile(self._options[CONF_PROFILE])
        defaults = {
            CONF_PRICE_ENTITY: None,
            CONF_AUTO_OFF_MIN: profile.auto_off_s / 60,
            CONF_MAX_CYCLE_MIN: 0,
            CONF_WASHDATA_ENTRY: None,
            CONF_MAINTENANCE_H: 0,
            CONF_ICONS: _icon_defaults({}, profile),
        }
        return self.async_show_form(
            step_id="extras",
            data_schema=_extras_schema(defaults, has_power=has_power, washdata_choices=washdata),
        )

    def _create_entry(self) -> config_entries.ConfigFlowResult:
        return self.async_create_entry(title=self._name, data=self._data, options=self._options)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Change the switch and power sensor; the entry is reloaded."""
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            switch = user_input[CONF_SWITCH_ENTITY]
            if any(
                other.entry_id != entry.entry_id and other.unique_id == switch
                for other in self.hass.config_entries.async_entries(DOMAIN)
            ):
                return self.async_abort(reason="already_configured")
            old_switch = entry.data.get(CONF_SWITCH_ENTITY)
            if old_switch and old_switch != switch:
                _unhide_switch(self.hass, old_switch)
            data: dict[str, Any] = {CONF_SWITCH_ENTITY: switch}
            if user_input.get(CONF_POWER_ENTITY):
                data[CONF_POWER_ENTITY] = user_input[CONF_POWER_ENTITY]
            return self.async_update_reload_and_abort(
                entry,
                unique_id=switch,
                data=data,
                reason="reconfigure_successful",
            )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_reconfigure_schema(
                {
                    CONF_SWITCH_ENTITY: entry.data.get(CONF_SWITCH_ENTITY),
                    CONF_POWER_ENTITY: entry.data.get(CONF_POWER_ENTITY),
                }
            ),
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> AdvancedDeviceOptionsFlow:
        """Return the options flow for this entry."""
        return AdvancedDeviceOptionsFlow()


class AdvancedDeviceOptionsFlow(config_entries.OptionsFlowWithReload):
    """Change profile, thresholds and shutdown lock of an existing entry."""

    def __init__(self) -> None:
        self._options: dict[str, Any] = {}

    def _has_power(self) -> bool:
        return bool(self.config_entry.data.get(CONF_POWER_ENTITY))

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Profile, apply-profile switch and original-switch visibility."""
        current = dict(self.config_entry.options)
        if user_input is not None:
            self._options = current
            profile_key = user_input[CONF_PROFILE]
            changed = profile_key != current.get(CONF_PROFILE, "generic")
            self._options[CONF_PROFILE] = profile_key
            self._options[CONF_HIDE_ORIGINAL] = user_input[CONF_HIDE_ORIGINAL]
            if user_input[CONF_APPLY_PROFILE] and changed:
                profile = get_profile(profile_key)
                self._options.update(asdict(profile.power))
                self._options[CONF_PROTECTION] = profile.protection
                self._options.pop(CONF_ICONS, None)  # falls back to the profile icons
            if not self._has_power():
                return await self.async_step_extras()
            return await self.async_step_power()

        return self.async_show_form(
            step_id="init",
            data_schema=_options_init_schema(
                {
                    CONF_PROFILE: current.get(CONF_PROFILE, "generic"),
                    CONF_HIDE_ORIGINAL: current.get(CONF_HIDE_ORIGINAL, True),
                }
            ),
        )

    async def async_step_power(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Thresholds; defaults are the stored values, falling back to the profile."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate_power(user_input)
            if not errors:
                self._options.update(user_input)
                return await self.async_step_protection()
            defaults: Mapping[str, Any] = user_input
        else:
            profile = asdict(get_profile(self._options[CONF_PROFILE]).power)
            defaults = {key: self._options.get(key, profile[key]) for key in _POWER_KEYS}

        return self.async_show_form(
            step_id="power",
            data_schema=_power_schema(defaults),
            errors=errors,
        )

    async def async_step_protection(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Shutdown lock; an empty pre-action field clears the stored value."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = _validate_protection(self._options[CONF_STANDBY_W], user_input)
            if not errors:
                self._options.pop(CONF_PRE_ACTION, None)
                self._options.update(user_input)
                return await self.async_step_extras()
            defaults: Mapping[str, Any] = user_input
        else:
            profile = get_profile(self._options[CONF_PROFILE])
            defaults = {
                CONF_PROTECTION: self._options.get(CONF_PROTECTION, profile.protection),
                CONF_PRE_ACTION: self._options.get(CONF_PRE_ACTION),
                CONF_DELAY_S: self._options.get(CONF_DELAY_S, 0),
                CONF_MAX_WAIT_S: self._options.get(CONF_MAX_WAIT_S, 0),
                CONF_REENABLE: self._options.get(CONF_REENABLE, False),
                CONF_LOCK_DEFAULT_MIN: self._options.get(
                    CONF_LOCK_DEFAULT_MIN, DEFAULT_LOCK_DEFAULT_MIN
                ),
            }

        return self.async_show_form(
            step_id="protection",
            data_schema=_protection_schema(defaults),
            errors=errors,
        )

    async def async_step_extras(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Price, auto-off, max cycle, maintenance and icons; stored values are the defaults."""
        has_power = self._has_power()
        washdata = _washdata_choices(self.hass)
        if user_input is not None:
            _drop_stale_washdata(self.hass, self._options)
            _store_extras(self._options, user_input, has_power, bool(washdata))
            return self.async_create_entry(data=self._options)

        profile = get_profile(self._options[CONF_PROFILE])
        defaults = {
            CONF_PRICE_ENTITY: self._options.get(CONF_PRICE_ENTITY),
            CONF_AUTO_OFF_MIN: self._options.get(CONF_AUTO_OFF_MIN, profile.auto_off_s / 60),
            CONF_MAX_CYCLE_MIN: self._options.get(CONF_MAX_CYCLE_MIN, 0),
            CONF_WASHDATA_ENTRY: self._options.get(CONF_WASHDATA_ENTRY),
            CONF_MAINTENANCE_H: self._options.get(CONF_MAINTENANCE_H, 0),
            CONF_ICONS: _icon_defaults(self._options.get(CONF_ICONS, {}), profile),
        }
        return self.async_show_form(
            step_id="extras",
            data_schema=_extras_schema(defaults, has_power=has_power, washdata_choices=washdata),
        )
