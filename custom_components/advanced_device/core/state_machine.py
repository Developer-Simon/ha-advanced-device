"""Device state machine. Must not import Home Assistant.

Task 5 implements status from plug and power only. Task 6 adds the shutdown
protection flow for turning off. Task 7 adds the one-time lock, force off,
external-off re-enable and auto off. Task 8 (part A) adds cycles, operating
hours, maintenance and problems. WashData and snapshot/restore are still
stubbed and arrive in part B.
"""

from __future__ import annotations

import math

from .cycle import CycleResult, CycleTracker, OperatingCounter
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
from .power import BandClassifier, PowerSmoother, band_for

_BAND_STATUS: dict[Band, Status] = {
    Band.STANDBY: Status.STANDBY,
    Band.IDLE: Status.IDLE,
    Band.RUNNING: Status.RUNNING,
}

_MAX_REENABLES = 3
_LAST_CYCLE_KEYS = ("duration_s", "energy_kwh", "cost", "end")


def _as_float(value: object, default: float | None = None) -> float | None:
    try:
        result = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return default
    return result if math.isfinite(result) else default


def _as_int(value: object, default: int) -> int:
    try:
        return int(value)  # type: ignore[call-overload]
    except (TypeError, ValueError, OverflowError):
        return default


def _parse_last_cycle(value: object) -> CycleResult | None:
    if not isinstance(value, dict) or any(k not in value for k in _LAST_CYCLE_KEYS):
        return None
    end = _as_float(value["end"])
    duration = _as_float(value["duration_s"])
    energy = _as_float(value["energy_kwh"])
    if end is None or duration is None or energy is None:
        return None
    cost = None if value["cost"] is None else _as_float(value["cost"])
    if value["cost"] is not None and cost is None:
        return None
    return CycleResult(
        start=end - duration, end=end, duration_s=duration, energy_kwh=energy, cost=cost
    )


_PAUSED_WASHDATA_STATES = frozenset({"paused", "user_paused"})
_RELEASE_WASHDATA_STATES = frozenset({"finished", "clean", "off", "idle"})
_BLOCK_WASHDATA_STATES = frozenset({"running", "paused", "user_paused", "ending", "anti_wrinkle"})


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
        self._cycle = CycleTracker(config.min_cycle_s)
        self._counter = OperatingCounter()
        self._price: float | None = None
        self._cycles_total = 0
        self._last_cycle: CycleResult | None = None
        self._last_smoothed: float | None = None
        self._power_missing = False
        self._cycle_too_long = False
        self._last_raw: float | None = None
        self._settle_until: float | None = None

    # ----- inputs -------------------------------------------------------------

    def on_plug(self, ts: float, state: PlugState) -> list[Action]:
        self._counter.flush(ts)
        if state is self._plug:
            return []
        if state is not PlugState.ON:
            self._feed_gap(ts)
        first_reading = self._plug is None
        self._plug = state
        self._sync_counting(ts)
        if state is PlugState.OFF:
            self._power_missing = False
            self._last_raw = None
            self._settle_until = None
        if state is PlugState.ON:
            self._expect_off = False
            if self._reenabling:
                self._reenabling = False
                return []
            if self._cycle.active:
                # Plug blip: the cycle went on, so restore the band instead of STARTING.
                self._set_status(ts, self._confirmed_status())
            elif not self._cfg.has_power or self._cfg.power.standby_w == 0:
                self._set_status(ts, Status.ON)
            else:
                self._set_status(ts, Status.STARTING)
            return []
        if state is PlugState.UNAVAILABLE:
            # A gap, not an end: the cycle, smoother and classifier survive it.
            self._clear_shutdown()
            self._expect_off = False
            self._reenabling = False
            self._reenable_count = 0
            self._auto_off_fired = False
            self._set_status(ts, Status.UNAVAILABLE)
            return []
        if not first_reading and not self._expect_off and self._may_reenable():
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
        self._set_status(ts, Status.OFF)
        if self._cfg.washdata:
            return []
        return self._end_cycle(ts)

    def on_power(self, ts: float, watts: float | None) -> list[Action]:
        self._counter.flush(ts)
        self._check_cycle_too_long(ts)
        self._power_missing = watts is None
        self._last_raw = watts
        self._settle_until = None
        if watts is None:
            self._feed_gap(ts)
            self._standby_since = None
            self._classifier.drop_pending()
        if watts is None and self._shutting_down:
            self._shutdown_at = None
        if watts is None or not self._sensing():
            return []
        if self._cfg.power.smoothing_s > 0:
            self._settle_until = ts + self._cfg.power.smoothing_s
        return self._evaluate_power(ts, watts)

    def _evaluate_power(self, ts: float, watts: float) -> list[Action]:
        smoothed = self._smoother.add(ts, watts)
        self._last_smoothed = smoothed
        band = self._classifier.update(ts, smoothed)
        actions = self._on_confirmed(ts, band)
        # A new standby phase starts only with a numeric reading in the standby band.
        if (
            self._status is Status.STANDBY
            and self._standby_since is None
            and band_for(smoothed, self._cfg.power) is Band.STANDBY
        ):
            self._standby_since = ts
        if self._cycle.active:
            self._cycle.add_power(ts, smoothed)
        return actions

    def on_tick(self, ts: float) -> list[Action]:
        self._counter.flush(ts)
        self._check_cycle_too_long(ts)
        self._expire_lock(ts)
        if self._shutting_down:
            if self._shutdown_at is not None and ts >= self._shutdown_at:
                return self._send_off()
            if self._wait_deadline is not None and ts >= self._wait_deadline:
                return self._abort_shutdown(ts)
        if not self._sensing():
            return []
        actions = self._reevaluate_smoothed(ts)
        actions = actions + self._on_confirmed(ts, self._classifier.tick(ts))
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
        self._price = price

    def reset_maintenance(self) -> None:
        self._counter.reset_maintenance()

    def on_switch_failed(self, ts: float, wanted_on: bool) -> list[Action]:
        if wanted_on:
            self._reenabling = False
            return []
        self._expect_off = False
        if not self._shutting_down:
            return []
        self._clear_shutdown()
        self._set_status(ts, self._confirmed_status())
        return [FireEvent("shutdown_aborted", {"reason": "switch_failed"})]

    def on_washdata_state(self, ts: float, state: str | None) -> list[Action]:
        self._washdata_state = state
        if not self._shutting_down or self._expect_off:
            return []
        verdict = self._washdata_verdict()
        if verdict is False:
            self._shutdown_at = None
            return []
        if verdict is True:
            if self._cfg.delay_s <= 0:
                return self._send_off()
            self._shutdown_at = ts + self._cfg.delay_s
        return []

    def on_washdata_cycle(self, ts: float, started: bool) -> list[Action]:
        self._counter.flush(ts)
        self._check_cycle_too_long(ts)
        if not self._cfg.washdata:
            return []
        if started:
            if self._cycle.active:
                return []
            return self._start_cycle(ts)
        return self._end_cycle(ts)

    def snapshot(self) -> dict:
        last = self._last_cycle
        return {
            "version": 1,
            "lock_until": self._lock_until,
            "lock_active": self._lock,
            "cycles_total": self._cycles_total,
            "last_cycle": None
            if last is None
            else {
                "duration_s": last.duration_s,
                "energy_kwh": last.energy_kwh,
                "cost": last.cost,
                "end": last.end,
            },
            "operating_s_total": self._counter.total_s,
            "operating_s_since_maintenance": self._counter.since_maintenance_s,
            "cycle": None
            if self._cfg.washdata or not self._cycle.active or self._cycle.started_at is None
            else {"start": self._cycle.started_at, "energy_ws": self._cycle.energy_ws},
        }

    def restore(self, data: dict, now: float) -> None:
        if not isinstance(data, dict) or data.get("version") != 1:
            return
        lock_until = _as_float(data.get("lock_until"))
        if data.get("lock_active") is True and (lock_until is None or lock_until > now):
            self._lock = True
            self._lock_until = lock_until
        else:
            self._lock = False
            self._lock_until = None
        self._cycles_total = max(0, _as_int(data.get("cycles_total"), 0))
        self._last_cycle = _parse_last_cycle(data.get("last_cycle"))
        self._counter.total_s = _as_float(data.get("operating_s_total"), 0.0) or 0.0
        self._counter.since_maintenance_s = (
            _as_float(data.get("operating_s_since_maintenance"), 0.0) or 0.0
        )
        if not self._cfg.washdata:
            self._restore_cycle(data.get("cycle"), now)

    def _restore_cycle(self, value: object, now: float) -> None:
        if not isinstance(value, dict):
            return
        start = _as_float(value.get("start"))
        energy_ws = _as_float(value.get("energy_ws"))
        if start is None or energy_ws is None or energy_ws < 0 or start > now:
            return
        self._cycle.resume(start, energy_ws, now)

    def _reevaluate_smoothed(self, ts: float) -> list[Action]:
        """Let the smoothed power settle towards the last raw reading without new samples."""
        if self._last_raw is None or self._settle_until is None:
            return []
        if ts >= self._settle_until:
            self._settle_until = None
        return self._evaluate_power(ts, self._last_raw)

    def next_wakeup(self) -> float | None:
        times = [
            t
            for t in (
                self._settle_until,
                self._classifier.pending_until,
                self._shutdown_at,
                self._wait_deadline,
                self._lock_until,
                self._auto_off_due_at(),
                self._cycle_deadline(),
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
        return self._cycle.active

    @property
    def cycles_total(self) -> int:
        return self._cycles_total

    @property
    def last_cycle_duration_s(self) -> float | None:
        return None if self._last_cycle is None else self._last_cycle.duration_s

    @property
    def last_cycle_energy_kwh(self) -> float | None:
        return None if self._last_cycle is None else self._last_cycle.energy_kwh

    @property
    def last_cycle_cost(self) -> float | None:
        return None if self._last_cycle is None else self._last_cycle.cost

    @property
    def last_cycle_end(self) -> float | None:
        return None if self._last_cycle is None else self._last_cycle.end

    @property
    def operating_s_total(self) -> float:
        return self._counter.total_s

    @property
    def operating_s_since_maintenance(self) -> float:
        return self._counter.since_maintenance_s

    @property
    def maintenance_due(self) -> bool:
        return self._counter.due(self._cfg.maintenance_interval_h)

    @property
    def problems(self) -> frozenset[str]:
        found: set[str] = set()
        if self._cfg.has_power and self._plug is PlugState.ON and self._power_missing:
            found.add("power_missing")
        if self._cycle_too_long:
            found.add("cycle_too_long")
        return frozenset(found)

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
        self._last_smoothed = None

    def _on_confirmed(self, ts: float, band: Band | None) -> list[Action]:
        if band is None or self._power_missing:
            return []
        return self._set_band(ts, band)

    def _set_band(self, ts: float, band: Band) -> list[Action]:
        if band is not Band.RUNNING:
            self._reenable_count = 0
        if self._cfg.washdata:
            return self._apply_band(ts, band)
        if band is not Band.RUNNING:
            ended = self._end_cycle(ts)
            return ended + self._apply_band(ts, band)
        actions = self._apply_band(ts, band)
        if not self._shutting_down and not self._cycle.active:
            actions = self._start_cycle(ts) + actions
        return actions

    def _washdata_verdict(self) -> bool | None:
        if not self._cfg.washdata:
            return None
        if self._washdata_state in _RELEASE_WASHDATA_STATES:
            return self._classifier.confirmed is not Band.RUNNING
        if self._washdata_state in _BLOCK_WASHDATA_STATES:
            return False
        return None

    def _apply_band(self, ts: float, band: Band) -> list[Action]:
        if self._shutting_down:
            if self._expect_off:
                return []
            verdict = self._washdata_verdict()
            released = verdict if verdict is not None else band is Band.STANDBY
            if released:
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
        verdict = self._washdata_verdict()
        if verdict is None:
            standby_path = self._status is Status.STANDBY and not self._power_missing
        else:
            standby_path = verdict
        if standby_path:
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
            if self._standby_since is None and not self._power_missing:
                self._standby_since = ts
        else:
            self._standby_since = None
        self._status = status
        self._sync_counting(ts)

    def _counting_now(self) -> bool:
        if self._cfg.has_power:
            return self._status is Status.RUNNING
        return self._plug is PlugState.ON

    def _sync_counting(self, ts: float) -> None:
        self._counter.set_counting(ts, self._counting_now())

    def _feed_gap(self, ts: float) -> None:
        if self._cycle.active:
            self._cycle.add_power(ts, 0.0)

    def _start_cycle(self, ts: float) -> list[Action]:
        self._cycle.start(ts)
        if self._last_smoothed is not None:
            self._cycle.add_power(ts, self._last_smoothed)
        return [FireEvent("cycle_started", {})]

    def _end_cycle(self, ts: float) -> list[Action]:
        if not self._cycle.active:
            return []
        result = self._cycle.finish(ts, self._price)
        self._cycle_too_long = False
        if result is None:
            return []
        self._cycles_total += 1
        self._last_cycle = result
        return [
            FireEvent(
                "cycle_finished",
                {
                    "duration_s": result.duration_s,
                    "energy_kwh": result.energy_kwh,
                    "cost": result.cost,
                },
            )
        ]

    def _check_cycle_too_long(self, ts: float) -> None:
        started = self._cycle.started_at
        if (
            self._cycle.active
            and started is not None
            and self._cfg.max_cycle_s > 0
            and ts - started >= self._cfg.max_cycle_s
        ):
            self._cycle_too_long = True

    def _cycle_deadline(self) -> float | None:
        started = self._cycle.started_at
        if (
            not self._cycle.active
            or started is None
            or self._cycle_too_long
            or self._cfg.max_cycle_s <= 0
        ):
            return None
        return started + self._cfg.max_cycle_s

    def _may_reenable(self) -> bool:
        running = self._cycle.active if self._cfg.washdata else self._status is Status.RUNNING
        return (
            self._protection
            and self._cfg.reenable_on_external_off
            and running
            and self._reenable_count < _MAX_REENABLES
            and self._washdata_state not in _PAUSED_WASHDATA_STATES
        )

    def _auto_off_due_at(self) -> float | None:
        if (
            self._cfg.auto_off_s <= 0
            or self._auto_off_fired
            or self._status is not Status.STANDBY
            or self._plug is not PlugState.ON
            or self._power_missing
            or self._standby_since is None
        ):
            return None
        return self._standby_since + self._cfg.auto_off_s

    def _fire_auto_off(self, ts: float) -> list[Action]:
        actions = self._request_off(ts, "auto_off")
        self._auto_off_fired = True
        return actions
