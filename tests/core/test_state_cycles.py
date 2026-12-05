import pytest
from core.model import FireEvent, PlugState, Status


def _finished(acts):
    return [a for a in acts if isinstance(a, FireEvent) and a.kind == "cycle_finished"]


def test_cycle_events_and_stats(make):
    m = make(min_cycle_s=60)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 1000)
    assert FireEvent("cycle_started", {}) in m.on_tick(20)
    m.on_power(3620, 1)
    acts = m.on_tick(3680)  # standby bestätigt
    ev = next(a for a in acts if isinstance(a, FireEvent) and a.kind == "cycle_finished")
    assert ev.data["duration_s"] == pytest.approx(3660)
    assert m.cycles_total == 1
    assert m.last_cycle_duration_s == pytest.approx(3660)
    assert m.last_cycle_end == pytest.approx(3680)
    assert m.last_cycle_energy_kwh is not None and m.last_cycle_energy_kwh > 0
    assert not m.cycle_active


def test_short_spike_not_counted(make):
    m = make(min_cycle_s=600)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 1000)
    m.on_tick(20)  # Zyklus startet
    assert m.cycle_active
    m.on_power(30, 1)
    acts = m.on_tick(90)  # standby bestätigt nach 70 s Zyklus
    assert _finished(acts) == []
    assert m.cycles_total == 0
    assert m.last_cycle_duration_s is None
    assert not m.cycle_active


def test_operating_hours_without_sensor(make):
    m = make(has_power=False)
    m.on_plug(0, PlugState.ON)
    m.on_plug(3600, PlugState.OFF)
    assert m.operating_s_total == 3600


def test_maintenance_due_and_reset(make):
    m = make(maintenance_interval_h=1)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 50)
    m.on_tick(20)
    assert m.status is Status.RUNNING
    m.on_power(3620, 50)
    assert m.operating_s_since_maintenance == pytest.approx(3600)
    assert m.maintenance_due
    m.reset_maintenance()
    assert not m.maintenance_due
    assert m.operating_s_since_maintenance == 0
    assert m.operating_s_total == pytest.approx(3600)


def test_power_missing_problem(m_running):
    m_running.on_power(30, None)
    assert "power_missing" in m_running.problems
    m_running.on_power(40, 50)
    assert "power_missing" not in m_running.problems


def test_cycle_too_long(make):
    m = make(max_cycle_s=100)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 50)
    m.on_tick(20)
    assert m.cycle_active
    assert m.next_wakeup() == pytest.approx(120)
    m.on_power(60, 50)
    m.on_tick(119)
    assert "cycle_too_long" not in m.problems
    m.on_tick(120)
    assert "cycle_too_long" in m.problems


def test_cost_uses_price(make):
    m = make()
    m.set_price(0.3)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 1000)
    m.on_tick(20)
    m.on_power(3620, 1)
    ev = _finished(m.on_tick(3680))[0]
    assert ev.data["energy_kwh"] > 0
    assert ev.data["cost"] == pytest.approx(ev.data["energy_kwh"] * 0.3)
    assert m.last_cycle_cost == pytest.approx(ev.data["cost"])
