"""Power smoothing and band classification. Must not import Home Assistant."""

from collections import deque

from .model import Band, PowerConfig


class PowerSmoother:
    """Time-weighted mean of a step function over the last ``window_s`` seconds.

    Each sample holds its value until the next sample. Before a second sample
    exists, or when no time is covered, the current value is returned.
    """

    def __init__(self, window_s: float) -> None:
        self._window_s = window_s
        self._samples: deque[tuple[float, float]] = deque()

    def add(self, ts: float, watts: float) -> float:
        if self._window_s <= 0:
            self._samples.clear()
            return watts

        if self._samples and self._samples[-1][0] == ts:
            self._samples.pop()
        self._samples.append((ts, watts))

        lo = ts - self._window_s
        # Drop samples whose segment ends before the window starts.
        while len(self._samples) >= 2 and self._samples[1][0] <= lo:
            self._samples.popleft()

        total_s = 0.0
        weighted = 0.0
        samples = list(self._samples)
        for i, (start, value) in enumerate(samples):
            end = samples[i + 1][0] if i + 1 < len(samples) else ts
            covered = min(end, ts) - max(start, lo)
            if covered > 0:
                total_s += covered
                weighted += covered * value
        if total_s <= 0:
            return watts
        return weighted / total_s

    def reset(self) -> None:
        self._samples.clear()


def band_for(watts: float, cfg: PowerConfig) -> Band:
    if cfg.standby_w > 0 and watts < cfg.standby_w:
        return Band.STANDBY
    if watts >= cfg.running_w:
        return Band.RUNNING
    return Band.IDLE


class BandClassifier:
    """Confirms a power band only after it has been held for the band's duration."""

    def __init__(self, cfg: PowerConfig) -> None:
        self._cfg = cfg
        self.confirmed: Band | None = None
        self.pending_until: float | None = None
        self._candidate: Band | None = None
        self._candidate_start: float | None = None

    def update(self, ts: float, watts: float) -> Band | None:
        band = band_for(watts, self._cfg)
        if band is self.confirmed:
            self._candidate = None
            self._candidate_start = None
            self.pending_until = None
            return None
        if band is not self._candidate:
            self._candidate = band
            self._candidate_start = ts
        self.pending_until = self._candidate_start + self._duration(band)
        return self._confirm_if_due(ts)

    def tick(self, ts: float) -> Band | None:
        return self._confirm_if_due(ts)

    def drop_pending(self) -> None:
        """Forget an unconfirmed candidate (power gap). The confirmed band is kept."""
        self._candidate = None
        self._candidate_start = None
        self.pending_until = None

    def reset(self) -> None:
        self.confirmed = None
        self.pending_until = None
        self._candidate = None
        self._candidate_start = None

    def _duration(self, band: Band) -> float:
        if band is Band.STANDBY:
            return self._cfg.standby_s
        if band is Band.IDLE:
            return self._cfg.idle_s
        return self._cfg.running_s

    def _confirm_if_due(self, ts: float) -> Band | None:
        if self._candidate is None or self.pending_until is None:
            return None
        if ts < self.pending_until:
            return None
        self.confirmed = self._candidate
        self._candidate = None
        self._candidate_start = None
        self.pending_until = None
        return self.confirmed
