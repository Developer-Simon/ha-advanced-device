from dataclasses import replace

import pytest
from core.model import Band, PowerConfig
from core.power import BandClassifier, PowerSmoother, band_for


def test_smoother_window_zero_is_raw():
    s = PowerSmoother(0)
    s.add(0, 100)
    assert s.add(1, 5) == 5


def test_smoother_time_weighted():
    s = PowerSmoother(10)
    s.add(0, 0)
    s.add(5, 100)  # 0 W für 5 s, dann 100 W
    assert s.add(10, 100) == pytest.approx(50)  # Fenster [0,10]: 5 s à 0, 5 s à 100
    assert s.add(20, 100) == pytest.approx(100)  # alte Werte aus dem Fenster gefallen


CFG = PowerConfig(standby_w=2, standby_s=60, idle_s=30, running_w=10, running_s=20, smoothing_s=0)


def test_band_for_boundaries():
    assert band_for(1.9, CFG) is Band.STANDBY
    assert band_for(2, CFG) is Band.IDLE
    assert band_for(10, CFG) is Band.RUNNING


def test_band_for_standby_zero_never_standby():
    assert band_for(0, replace(CFG, standby_w=0)) is Band.IDLE


def test_band_for_standby_zero_negative_watts_not_standby():
    assert band_for(-1.0, replace(CFG, standby_w=0)) is Band.IDLE


def test_classifier_confirms_after_own_duration():
    c = BandClassifier(CFG)
    assert c.update(0, 50) is None and c.pending_until == 20
    assert c.tick(19.9) is None
    assert c.tick(20) is Band.RUNNING and c.confirmed is Band.RUNNING


def test_classifier_idle_uses_idle_duration():
    c = BandClassifier(CFG)
    c.update(0, 5)
    assert c.pending_until == 30


def test_classifier_band_change_restarts_timer():
    c = BandClassifier(CFG)
    c.update(0, 50)
    c.update(10, 1)
    assert c.tick(20) is None and c.pending_until == 70


def test_classifier_same_band_does_not_reconfirm():
    c = BandClassifier(CFG)
    c.update(0, 50)
    c.tick(20)
    assert c.update(30, 60) is None and c.pending_until is None
