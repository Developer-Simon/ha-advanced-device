"""Device state machine. Must not import Home Assistant.

Task 5 implements status from plug and power only. Task 6 adds the shutdown
protection flow for turning off. Lock, cycle and maintenance logic are stubbed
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

    # ----- inputs -------------------------------------------------------------

    def on_plug(self, ts: float, state: PlugState) -> list[Action]:
        if state is self._plug:
            return []
        self._plug = state
        if state is PlugState.ON:
            if not self._cfg.has_power or self._cfg.power.standby_w == 0:
                self._status = Status.ON
            else:
                self._status = Status.STARTING
            return []
        self._reset_sensing()
        self._clear_shutdown()
        self._expect_off = False
        self._status = Status.OFF if state is PlugState.OFF else Status.UNAVAILABLE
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
        if self._shutting_down:
            if self._shutdown_at is not None and ts >= self._shutdown_at:
                return self._send_off()
            if self._wait_deadline is not None and ts >= self._wait_deadline:
                return self._abort_shutdown()
        if not self._sensing():
            return []
        return self._on_confirmed(ts, self._classifier.tick(ts))

    def turn_on(self, ts: float) -> list[Action]:
        if self._shutting_down:
            self._clear_shutdown()
            self._status = self._confirmed_status()
        off_in_flight = self._expect_off
        self._expect_off = False
        if self._plug is not PlugState.ON or off_in_flight:
            return [SwitchPlug(True)]
        return []

    def turn_off(self, ts: float) -> list[Action]:
        if self._plug is PlugState.OFF:
            return []
        return self._request_off(ts, "user")

    def force_off(self, ts: float) -> list[Action]:
        raise NotImplementedError

    def lock_once(self, ts: float, duration_s: float | None = None) -> list[Action]:
        raise NotImplementedError

    def unlock_once(self, ts: float) -> list[Action]:
        raise NotImplementedError

    def set_protection(self, enabled: bool) -> None:
        if enabled and (not self._cfg.has_power or self._cfg.power.standby_w == 0):
            raise ValueError("protection_needs_standby")
        self._protection = enabled

    def set_price(self, price: float | None) -> None:
        raise NotImplementedError

    def reset_maintenance(self) -> None:
        raise NotImplementedError

    def on_washdata_state(self, ts: float, state: str | None) -> list[Action]:
        raise NotImplementedError

    def on_washdata_cycle(self, ts: float, started: bool) -> list[Action]:
        raise NotImplementedError

    def snapshot(self) -> dict:
        raise NotImplementedError

    def restore(self, data: dict, now: float) -> None:
        raise NotImplementedError

    def next_wakeup(self) -> float | None:
        times = [
            t
            for t in (self._classifier.pending_until, self._shutdown_at, self._wait_deadline)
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
        raise NotImplementedError

    @property
    def lock_until(self) -> float | None:
        raise NotImplementedError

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
        self._status = _BAND_STATUS[band]
        return []

    def _request_off(self, ts: float, source: str) -> list[Action]:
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
        self._status = Status.SHUTTING_DOWN
        self._shutdown_at = None
        self._wait_deadline = ts + self._cfg.max_wait_s if self._cfg.max_wait_s > 0 else None

    def _send_off(self) -> list[Action]:
        self._shutdown_at = None
        self._wait_deadline = None
        self._expect_off = True
        return [SwitchPlug(False)]

    def _abort_shutdown(self) -> list[Action]:
        self._clear_shutdown()
        self._expect_off = False
        self._status = self._confirmed_status()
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
