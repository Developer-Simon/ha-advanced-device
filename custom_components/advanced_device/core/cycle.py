"""Cycle tracking and operating-time counting. Must not import Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass

_J_PER_KWH = 3_600_000.0


@dataclass(frozen=True)
class CycleResult:
    start: float
    end: float
    duration_s: float
    energy_kwh: float
    cost: float | None


class CycleTracker:
    """Integrates power over one cycle as a step function.

    Each power value holds until the next ``add_power`` call or until ``finish``.
    ``add_power`` has no effect unless a cycle is active.
    """

    def __init__(self, min_cycle_s: float) -> None:
        self._min_cycle_s = min_cycle_s
        self._active = False
        self._started_at: float | None = None
        self._last_ts = 0.0
        self._last_watts = 0.0
        self._energy_ws = 0.0

    @property
    def active(self) -> bool:
        return self._active

    @property
    def started_at(self) -> float | None:
        return self._started_at

    @property
    def energy_ws(self) -> float:
        return self._energy_ws

    def resume(self, start: float, energy_ws: float, ts: float) -> None:
        """Re-open a cycle that was active before a restart, without a start event."""
        self._active = True
        self._started_at = start
        self._last_ts = ts
        self._last_watts = 0.0
        self._energy_ws = energy_ws

    def start(self, ts: float) -> bool:
        if self._active:
            return False
        self._active = True
        self._started_at = ts
        self._last_ts = ts
        self._last_watts = 0.0
        self._energy_ws = 0.0
        return True

    def add_power(self, ts: float, watts: float) -> None:
        if not self._active:
            return
        self._integrate_to(ts)
        self._last_watts = watts

    def finish(self, ts: float, price: float | None) -> CycleResult | None:
        if not self._active:
            return None
        self._integrate_to(ts)
        self._active = False
        started_at = self._started_at
        self._started_at = None
        duration_s = ts - started_at
        if duration_s < self._min_cycle_s:
            return None
        energy_kwh = self._energy_ws / _J_PER_KWH
        cost = energy_kwh * price if price is not None else None
        return CycleResult(
            start=started_at,
            end=ts,
            duration_s=duration_s,
            energy_kwh=energy_kwh,
            cost=cost,
        )

    def _integrate_to(self, ts: float) -> None:
        self._energy_ws += self._last_watts * (ts - self._last_ts)
        self._last_ts = ts


class OperatingCounter:
    """Accumulates time spent in the counting state."""

    def __init__(self) -> None:
        self._counting = False
        self._last_ts = 0.0
        self.total_s = 0.0
        self.since_maintenance_s = 0.0

    def set_counting(self, ts: float, counting: bool) -> None:
        self.flush(ts)
        self._counting = counting

    def flush(self, ts: float) -> None:
        if self._counting:
            elapsed = ts - self._last_ts
            self.total_s += elapsed
            self.since_maintenance_s += elapsed
        self._last_ts = ts

    def reset_maintenance(self) -> None:
        self.since_maintenance_s = 0.0

    def due(self, interval_h: float) -> bool:
        return interval_h > 0 and self.since_maintenance_s >= interval_h * 3600
