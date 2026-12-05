"""Device state machine. Must not import Home Assistant.

Task 5 implements status from plug and power only. Shutdown, lock, cycle and
maintenance logic are stubbed and arrive in later tasks.
"""

from __future__ import annotations

from .model import (
    Action,
    Band,
    MachineConfig,
    PlugState,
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
        self._status = Status.OFF if state is PlugState.OFF else Status.UNAVAILABLE
        return []

    def on_power(self, ts: float, watts: float | None) -> list[Action]:
        if watts is None or not self._sensing():
            return []
        smoothed = self._smoother.add(ts, watts)
        band = self._classifier.update(ts, smoothed)
        return self._on_confirmed(ts, band)

    def on_tick(self, ts: float) -> list[Action]:
        if not self._sensing():
            return []
        return self._on_confirmed(ts, self._classifier.tick(ts))

    def turn_on(self, ts: float) -> list[Action]:
        if self._plug is not PlugState.ON:
            return [SwitchPlug(True)]
        return []

    def turn_off(self, ts: float) -> list[Action]:
        raise NotImplementedError

    def force_off(self, ts: float) -> list[Action]:
        raise NotImplementedError

    def lock_once(self, ts: float, duration_s: float | None = None) -> list[Action]:
        raise NotImplementedError

    def unlock_once(self, ts: float) -> list[Action]:
        raise NotImplementedError

    def set_protection(self, enabled: bool) -> None:
        raise NotImplementedError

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
        return self._classifier.pending_until

    # ----- read-only properties ----------------------------------------------

    @property
    def status(self) -> Status:
        return self._status

    @property
    def protection(self) -> bool:
        raise NotImplementedError

    @property
    def shutdown_at(self) -> float | None:
        raise NotImplementedError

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
        self._status = _BAND_STATUS[band]
        return []
