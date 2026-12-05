"""Runtime glue between Home Assistant and the pure-Python DeviceMachine."""

from __future__ import annotations

import contextlib
import logging
import math
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_point_in_time, async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .config_mapping import build_machine_config
from .const import (
    CONF_POWER_ENTITY,
    CONF_PRE_ACTION,
    CONF_PRICE_ENTITY,
    CONF_PROTECTION,
    CONF_SWITCH_ENTITY,
    CONF_WASHDATA_ENTRY,
    DOMAIN,
)
from .core.model import FireEvent, PlugState, RunPreAction, SwitchPlug
from .core.state_machine import DeviceMachine
from .washdata import WashDataLink

_LOGGER = logging.getLogger(__name__)

type AdvancedDeviceConfigEntry = ConfigEntry[AdvancedDeviceRuntime]

_STORE_VERSION = 1
_SAVE_DELAY_S = 30

_WASHDATA_ISSUE = "washdata_missing"

_PRE_ACTION_CALLS: dict[str, tuple[str, str]] = {
    "script": ("script", "turn_on"),
    "button": ("button", "press"),
    "input_button": ("input_button", "press"),
}


def _now() -> float:
    return dt_util.utcnow().timestamp()


def _plug_state(state: State | None) -> PlugState:
    if state is None:
        return PlugState.UNAVAILABLE
    if state.state == STATE_ON:
        return PlugState.ON
    if state.state == STATE_OFF:
        return PlugState.OFF
    return PlugState.UNAVAILABLE


def _number(state: State | None) -> float | None:
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        return None
    try:
        value = float(state.state)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _power_watts(state: State | None) -> float | None:
    value = _number(state)
    if value is not None and state.attributes.get("unit_of_measurement") == "kW":
        value *= 1000
    return value


class AdvancedDeviceRuntime:
    """Feeds HA state into the DeviceMachine and executes its actions."""

    def __init__(self, hass: HomeAssistant, entry: AdvancedDeviceConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.signal = f"{DOMAIN}_{entry.entry_id}"
        self.device_id = ""
        self._config = build_machine_config(entry.data, entry.options)
        self.machine = DeviceMachine(self._config, _now())
        self._washdata: WashDataLink | None = None
        self._unsubs: list[Callable[[], None]] = []
        self._timer: Callable[[], None] | None = None
        self._started = False
        self._store: Store[dict[str, Any]] = Store(
            hass, _STORE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )

    # ----- lifecycle -------------------------------------------------------

    async def async_start(self) -> None:
        """Restore saved state, subscribe to the sensors and feed their current state."""
        device = dr.async_get(self.hass).async_get_device(
            identifiers={(DOMAIN, self.entry.entry_id)}
        )
        self.device_id = device.id if device else ""

        # Load the saved state before WashData feeds its state in; no save runs before the end.
        data = await self._store.async_load()
        self._washdata = await self._async_start_washdata()

        if data:
            self.machine.restore(data.get("machine", {}), _now())
            protection = data.get("protection")
            option_unchanged = data.get("protection_option") == self.entry.options.get(
                CONF_PROTECTION
            )
            if isinstance(protection, bool) and option_unchanged:
                with contextlib.suppress(ValueError):
                    self.machine.set_protection(protection)

        switch = self.entry.data[CONF_SWITCH_ENTITY]
        price = self.entry.options.get(CONF_PRICE_ENTITY)
        if price:
            self._unsubs.append(
                async_track_state_change_event(self.hass, [price], self._on_price_event)
            )
            self.machine.set_price(_number(self.hass.states.get(price)))
        self._unsubs.append(
            async_track_state_change_event(self.hass, [switch], self._on_switch_event)
        )
        power = self.entry.data.get(CONF_POWER_ENTITY)
        if power:
            self._unsubs.append(
                async_track_state_change_event(self.hass, [power], self._on_power_event)
            )

        ts = _now()
        actions = self.machine.on_plug(ts, _plug_state(self.hass.states.get(switch)))
        if power:
            actions += self.machine.on_power(ts, _power_watts(self.hass.states.get(power)))
        self._started = True
        self._after_input(actions)

    async def async_stop(self) -> None:
        """Remove listeners and cancel the pending timer."""
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if self._washdata is not None:
            self._washdata.async_stop()
        self._cancel_timer()
        await self._store.async_save(self._data_to_save())

    @property
    def washdata(self) -> WashDataLink | None:
        """The active WashData link, or None when not configured or not found."""
        return self._washdata

    async def _async_start_washdata(self) -> WashDataLink | None:
        """Link the configured WashData entry. Without it, fall back to the own logic."""
        issue_id = f"{_WASHDATA_ISSUE}_{self.entry.entry_id}"
        washdata_entry = self.entry.options.get(CONF_WASHDATA_ENTRY)
        if not washdata_entry:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            return None

        link = WashDataLink(
            self.hass, washdata_entry, self._on_washdata_state, self._on_washdata_cycle
        )
        if await link.async_start():
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            return link

        _LOGGER.warning("WashData entry %s not found, using own cycle logic", washdata_entry)
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=_WASHDATA_ISSUE,
            translation_placeholders={"name": self.entry.title},
        )
        self.machine = DeviceMachine(replace(self._config, washdata=False), _now())
        return None

    # ----- user commands ---------------------------------------------------

    async def async_turn_on(self) -> None:
        self._after_input(self.machine.turn_on(_now()))

    async def async_turn_off(self) -> None:
        self._after_input(self.machine.turn_off(_now()))

    async def async_force_off(self) -> None:
        self._after_input(self.machine.force_off(_now()))

    async def async_lock_once(self, duration_s: float | None) -> None:
        self._after_input(self.machine.lock_once(_now(), duration_s))

    async def async_unlock_once(self) -> None:
        self._after_input(self.machine.unlock_once(_now()))

    def reset_maintenance(self) -> None:
        """Restart the operating-hours count since maintenance."""
        self.machine.reset_maintenance()
        self._after_input([])

    def set_protection(self, enabled: bool) -> None:
        """Enable or disable the shutdown lock. Raises ValueError if not allowed."""
        self.machine.set_protection(enabled)
        self._after_input([])

    # ----- HA event handlers -----------------------------------------------

    @callback
    def _on_switch_event(self, event: Event[EventStateChangedData]) -> None:
        state = _plug_state(event.data["new_state"])
        self._after_input(self.machine.on_plug(_now(), state))

    @callback
    def _on_power_event(self, event: Event[EventStateChangedData]) -> None:
        watts = _power_watts(event.data["new_state"])
        self._after_input(self.machine.on_power(_now(), watts))

    @callback
    def _on_price_event(self, event: Event[EventStateChangedData]) -> None:
        self.machine.set_price(_number(event.data["new_state"]))
        self._after_input([])

    @callback
    def _on_washdata_state(self, state: str | None) -> None:
        self._after_input(self.machine.on_washdata_state(_now(), state))

    @callback
    def _on_washdata_cycle(self, started: bool) -> None:
        self._after_input(self.machine.on_washdata_cycle(_now(), started))

    @callback
    def _on_timer(self, _now_dt: datetime) -> None:
        self._timer = None
        self._after_input(self.machine.on_tick(_now()))

    # ----- internals -------------------------------------------------------

    @callback
    def _after_input(self, actions: list[Any]) -> None:
        for action in actions:
            self._execute(action)
        self._schedule_timer()
        async_dispatcher_send(self.hass, self.signal)
        if self._started:
            self._store.async_delay_save(self._data_to_save, _SAVE_DELAY_S)

    def _data_to_save(self) -> dict[str, Any]:
        return {
            "machine": self.machine.snapshot(),
            "protection": self.machine.protection,
            "protection_option": self.entry.options.get(CONF_PROTECTION),
        }

    @callback
    def _schedule_timer(self) -> None:
        self._cancel_timer()
        wake = self.machine.next_wakeup()
        if wake is None:
            return
        self._timer = async_track_point_in_time(
            self.hass, self._on_timer, dt_util.utc_from_timestamp(wake)
        )

    @callback
    def _cancel_timer(self) -> None:
        if self._timer is not None:
            self._timer()
            self._timer = None

    @callback
    def _execute(self, action: object) -> None:
        if isinstance(action, SwitchPlug):
            service = "turn_on" if action.on else "turn_off"
            self._create_task(
                self._async_call_service(
                    "switch",
                    service,
                    {"entity_id": self.entry.data[CONF_SWITCH_ENTITY]},
                    wanted_on=action.on,
                ),
                f"switch.{service}",
            )
        elif isinstance(action, RunPreAction):
            pre_action = self.entry.options.get(CONF_PRE_ACTION)
            if not pre_action:
                _LOGGER.warning("Pre-action requested but none is configured")
                return
            domain = pre_action.split(".", 1)[0]
            call = _PRE_ACTION_CALLS.get(domain)
            if call is None:
                _LOGGER.warning("Unsupported pre-action domain: %s", domain)
                return
            self._create_task(
                self._async_call_service(call[0], call[1], {"entity_id": pre_action}),
                f"pre_action.{pre_action}",
            )
        elif isinstance(action, FireEvent):
            self.hass.bus.async_fire(
                f"{DOMAIN}_{action.kind}",
                {
                    "entry_id": self.entry.entry_id,
                    "device_id": self.device_id,
                    "name": self.entry.title,
                    **action.data,
                },
            )

    def _create_task(self, coro: Any, name: str) -> None:
        self.entry.async_create_background_task(self.hass, coro, name=f"{DOMAIN}_{name}")

    async def _async_call_service(
        self, domain: str, service: str, data: dict, wanted_on: bool | None = None
    ) -> None:
        try:
            await self.hass.services.async_call(domain, service, data, blocking=True)
        except Exception:
            _LOGGER.exception("Service %s.%s failed for %s", domain, service, data)
            if wanted_on is not None:
                self._after_input(self.machine.on_switch_failed(_now(), wanted_on))
