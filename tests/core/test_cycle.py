import pytest
from core.cycle import CycleTracker, OperatingCounter


def test_cycle_energy_and_cost():
    t = CycleTracker(min_cycle_s=60)
    t.start(0)
    t.add_power(0, 1000)
    t.add_power(1800, 0)
    r = t.finish(3600, price=0.30)
    assert r.duration_s == 3600
    assert r.energy_kwh == pytest.approx(0.5)
    assert r.cost == pytest.approx(0.15)


def test_short_cycle_discarded():
    t = CycleTracker(60)
    t.start(0)
    assert t.finish(59, None) is None
    assert not t.active


def test_cost_none_without_price():
    t = CycleTracker(0)
    t.start(0)
    t.add_power(0, 100)
    assert t.finish(10, None).cost is None


def test_operating_counter():
    c = OperatingCounter()
    c.set_counting(0, True)
    c.set_counting(3600, False)
    c.flush(7200)
    assert c.total_s == 3600
    assert c.due(1)
    assert not c.due(0)
    c.reset_maintenance()
    assert c.since_maintenance_s == 0
    assert c.total_s == 3600


def test_add_power_ignored_when_inactive():
    t = CycleTracker(0)
    t.add_power(0, 5000)  # vor start: ignoriert
    t.start(0)
    t.add_power(0, 1000)
    t.add_power(3600, 0)
    r = t.finish(3600, None)
    assert r.energy_kwh == pytest.approx(1.0)
    t.add_power(4000, 5000)  # nach finish: ignoriert
    assert not t.active
    assert t.finish(4000, None) is None


def test_flush_while_counting():
    c = OperatingCounter()
    c.set_counting(0, True)
    c.flush(100)
    assert c.total_s == 100
    c.flush(150)
    assert c.total_s == 150
