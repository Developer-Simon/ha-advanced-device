"""Device state machine. Must not import Home Assistant.

Task 5 implements status from plug and power only. Task 6 adds the shutdown
protection flow for turning off. Task 7 adds the one-time lock, force off,
external-off re-enable and auto off. Cycle and maintenance logic are stubbed
and arrive in later tasks.
"""

from __future__ import annotations

from .model import (
    Action,
    Band,
    FireEvent,
    MachineConfig,
    PlugState,
    RunPreAction,
    Status,
    SwitchPlug,
)
from .power import BandClassifier, PowerSmoother

_BAND_STATUS: dict[Band, Status] = {
    Band.STANDBY: Status.STANDBY,
    Band.IDLE: Status.IDLE,
    Band.RUNNING: Status.RUNNING,
}

_MAX_REENABLES = 3
_PAUSED_WASHDATA_STATES = frozenset({"paused", "user_paused"})


class DeviceMachine:
    def __init__(self, config: MachineConfig, now: float) -> None:
        self._cfg = config
        self._plug: PlugState | None = None
        self._status = Status.OFF
        self._smoother = PowerSmoother(config.power.smoothing_s)
        self._classifier = BandClassifier(config.power)
        self._protection = config.protection
        self._shutting_down = False
        self._shutdown_at: float | None = None
        self._wait_deadline: float | None = None
        self._expect_off = False
        self._lock = False
        self._lock_until: float | None = None
        self._reenable_count = 0
        self._reenabling = False
        self._washdata_state: str | None = None
        self._standby_since: float | None = None
        self._auto_off_fired = False

    # ----- inputs -------------------------------------------------------------

    def on_plug(self, ts: float, state: PlugState) -> list[Action]:
        if state is self._plug:
            return []
        self._plug = state
        if state is PlugState.ON:
            if self._reenabling:
                self._reenabling = False
                return []
            if not self._cfg.has_power or self._cfg.power.standby_w == 0:
                self._set_status(ts, Status.ON)
            else:
                self._set_status(ts, Status.STARTING)
            return []
        if state is PlugState.OFF and not self._expect_off and self._may_reenable():
            self._reenable_count += 1
            self._reenabling = True
            return [
                SwitchPlug(True),
                FireEvent("shutdown_blocked", {"reason": "external_off"}),
            ]
        self._reset_sensing()
        self._clear_shutdown()
        self._expect_off = False
        self._reenabling = False
        self._reenable_count = 0
        self._auto_off_fired = False
        self._set_status(ts, Status.OFF if state is PlugState.OFF else Status.UNAVAILABLE)
        return []

    def on_power(self, ts: float, watts: float | None) -> list[Action]:
        if watts is None and self._shutting_down:
            self._shutdown_at = None
        if watts is None or not self._sensing():
            return []
        smoothed = self._smoother.add(ts, watts)
        band = self._classifier.update(ts, smoothed)
        return self._on_confirmed(ts, band)

    def on_tick(self, ts: float) -> list[Action]:
        self._expire_lock(ts)
        if self._shutting_down:
            if self._shutdown_at is not None and ts >= self._shutdown_at:
                return self._send_off()
            if self._wait_deadline is not None and ts >= self._wait_deadline:
                return self._abort_shutdown(ts)
        if not self._sensing():
            return []
        actions = self._on_confirmed(ts, self._classifier.tick(ts))
        due = self._auto_off_due_at()
        if due is not None and ts >= due:
            actions = actions + self._fire_auto_off(ts)
        return actions

    def turn_on(self, ts: float) -> list[Action]:
        if self._shutting_down:
            self._clear_shutdown()
            self._set_status(ts, self._confirmed_status())
        off_in_flight = self._expect_off
        self._expect_off = False
        self._reenabling = False
        self._reenable_count = 0
        if self._plug is not PlugState.ON or off_in_flight:
            return [SwitchPlug(True)]
        return []

    def turn_off(self, ts: float) -> list[Action]:
        if self._plug is PlugState.OFF:
            return []
        return self._request_off(ts, "user")

    def force_off(self, ts: float) -> list[Action]:
        self._lock = False
        self._lock_until = None
        self._reenabling = False
        if self._shutting_down:
            self._clear_shutdown()
            self._set_status(ts, self._confirmed_status())
        if self._plug is PlugState.OFF:
            return []
        self._reenable_count = 0
        self._expect_off = True
        return [SwitchPlug(False)]

    def lock_once(self, ts: float, duration_s: float | None = None) -> list[Action]:
        duration = self._cfg.one_time_lock_default_s if duration_s is None else duration_s
        self._lock = True
        self._lock_until = ts + duration if duration > 0 else None
        return []

    def unlock_once(self, ts: float) -> list[Action]:
        self._lock = False
        self._lock_until = None
        return []

    def set_protection(self, enabled: bool) -> None:
        if enabled and (not self._cfg.has_power or self._cfg.power.standby_w == 0):
            raise ValueError("protection_needs_standby")
        self._protection = enabled

    def set_price(self, price: float | None) -> None:
        raise NotImplementedError

    def reset_maintenance(self) -> None:
        raise NotImplementedError

    def on_washdata_state(self, ts: float, state: str | None) -> list[Action]:
        self._washdata_state = state
        return []

    def on_washdata_cycle(self, ts: float, started: bool) -> list[Action]:
        raise NotImplementedError

    def snapshot(self) -> dict:
        raise NotImplementedError

    def restore(self, data: dict, now: float) -> None:
        raise NotImplementedError

    def next_wakeup(self) -> float | None:
        times = [
            t
            for t in (
                self._classifier.pending_until,
                self._shutdown_at,
                self._wait_deadline,
                self._lock_until,
                self._auto_off_due_at(),
            )
            if t is not None
        ]
        return min(times) if times else None

    # ----- read-only properties ----------------------------------------------

    @property
    def status(self) -> Status:
        return self._status

    @property
    def protection(self) -> bool:
        return self._protection

    @property
    def shutdown_at(self) -> float | None:
        return self._shutdown_at

    @property
    def lock_active(self) -> bool:
        return self._lock

    @property
    def lock_until(self) -> float | None:
        return self._lock_until

    @property
    def cycle_active(self) -> bool:
        raise NotImplementedError

    @property
    def cycles_total(self) -> int:
        raise NotImplementedError

    @property
    def last_cycle_duration_s(self) -> float | None:
        raise NotImplementedError

    @property
    def last_cycle_energy_kwh(self) -> float | None:
        raise NotImplementedError

    @property
    def last_cycle_cost(self) -> float | None:
        raise NotImplementedError

    @property
    def last_cycle_end(self) -> float | None:
        raise NotImplementedError

    @property
    def operating_s_total(self) -> float:
        raise NotImplementedError

    @property
    def operating_s_since_maintenance(self) -> float:
        raise NotImplementedError

    @property
    def maintenance_due(self) -> bool:
        raise NotImplementedError

    @property
    def problems(self) -> frozenset[str]:
        raise NotImplementedError

    # ----- internals ----------------------------------------------------------

    def _expire_lock(self, ts: float) -> None:
        if self._lock_until is not None and ts >= self._lock_until:
            self._lock = False
            self._lock_until = None

    def _sensing(self) -> bool:
        return self._plug is PlugState.ON and self._cfg.has_power

    def _reset_sensing(self) -> None:
        self._smoother.reset()
        self._classifier.reset()

    def _on_confirmed(self, ts: float, band: Band | None) -> list[Action]:
        if band is None:
            return []
        return self._set_band(ts, band)

    def _set_band(self, ts: float, band: Band) -> list[Action]:
        if band is not Band.RUNNING:
            self._reenable_count = 0
        if self._shutting_down:
            if self._expect_off:
                return []
            if band is Band.STANDBY:
                if self._cfg.delay_s <= 0:
                    return self._send_off()
                self._shutdown_at = ts + self._cfg.delay_s
            else:
                self._shutdown_at = None
            return []
        if band is Band.STANDBY and self._status is not Status.STANDBY:
            self._auto_off_fired = False
        self._set_status(ts, _BAND_STATUS[band])
        return []

    def _request_off(self, ts: float, source: str) -> list[Action]:
        self._expire_lock(ts)
        if self._lock:
            self._lock = False
            self._lock_until = None
            return [FireEvent("shutdown_blocked", {"reason": "one_time_lock"})]
        if self._shutting_down:
            return []
        if not self._protection or not self._sensing():
            return self._send_off()
        if self._status is Status.STANDBY:
            if self._cfg.delay_s <= 0:
                return self._send_off()
            self._begin_shutdown(ts)
            self._shutdown_at = ts + self._cfg.delay_s
            return []
        self._begin_shutdown(ts)
        if self._cfg.has_pre_action:
            return [RunPreAction()]
        return []

    def _begin_shutdown(self, ts: float) -> None:
        self._shutting_down = True
        self._set_status(ts, Status.SHUTTING_DOWN)
        self._shutdown_at = None
        self._wait_deadline = ts + self._cfg.max_wait_s if self._cfg.max_wait_s > 0 else None

    def _send_off(self) -> list[Action]:
        self._shutdown_at = None
        self._wait_deadline = None
        self._reenable_count = 0
        self._expect_off = True
        return [SwitchPlug(False)]

    def _abort_shutdown(self, ts: float) -> list[Action]:
        self._clear_shutdown()
        self._expect_off = False
        self._set_status(ts, self._confirmed_status())
        return [FireEvent("shutdown_aborted", {})]

    def _clear_shutdown(self) -> None:
        self._shutting_down = False
        self._shutdown_at = None
        self._wait_deadline = None

    def _confirmed_status(self) -> Status:
        band = self._classifier.confirmed
        if band is not None:
            return _BAND_STATUS[band]
        if not self._cfg.has_power or self._cfg.power.standby_w == 0:
            return Status.ON
        return Status.STARTING

    def _set_status(self, ts: float, status: Status) -> None:
        if status is Status.STANDBY:
            if self._standby_since is None:
                self._standby_since = ts
        else:
            self._standby_since = None
        self._status = status

    def _may_reenable(self) -> bool:
        return (
            self._protection
            and self._cfg.reenable_on_external_off
            and self._status is Status.RUNNING
            and self._reenable_count < _MAX_REENABLES
            and self._washdata_state not in _PAUSED_WASHDATA_STATES
        )

    def _auto_off_due_at(self) -> float | None:
        if (
            self._cfg.auto_off_s <= 0
            or self._auto_off_fired
            or self._status is not Status.STANDBY
            or self._plug is not PlugState.ON
            or self._standby_since is None
        ):
            return None
        return self._standby_since + self._cfg.auto_off_s

    def _fire_auto_off(self, ts: float) -> list[Action]:
        actions = self._request_off(ts, "auto_off")
        self._auto_off_fired = True
        return actions
