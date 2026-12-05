import pytest
from core.model import FireEvent, PlugState, Status, SwitchPlug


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


def test_washdata_cycle_drives_cycles(make):
    m = make(washdata=True)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 1000)
    acts = m.on_tick(20)
    assert m.status is Status.RUNNING
    assert FireEvent("cycle_started", {}) not in acts
    assert not m.cycle_active
    assert FireEvent("cycle_started", {}) in m.on_washdata_cycle(25, True)
    assert m.cycle_active
    m.on_power(3000, 1)
    acts = m.on_washdata_cycle(3600, False)
    assert len(_finished(acts)) == 1
    assert m.cycles_total == 1
    assert m.last_cycle_duration_s == pytest.approx(3575)
    assert not m.cycle_active


def test_washdata_blocks_release_while_running(make):
    m = make(protection=True, delay_s=30, washdata=True)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 50)
    m.on_tick(20)
    assert m.status is Status.RUNNING
    m.on_washdata_state(25, "running")
    m.turn_off(30)
    assert m.status is Status.SHUTTING_DOWN
    m.on_power(30, 1)
    m.on_tick(90)  # Band STANDBY bestätigt
    assert m.shutdown_at is None


def test_washdata_finished_releases(make):
    m = make(protection=True, delay_s=30, washdata=True)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 5)  # Band IDLE, nicht RUNNING
    m.on_tick(30)
    assert m.status is Status.IDLE
    m.turn_off(30)
    assert m.shutdown_at is None
    assert m.on_washdata_state(35, "finished") == []
    assert m.shutdown_at == pytest.approx(65)
    assert m.on_tick(65) == [SwitchPlug(False)]


def test_washdata_release_blocked_while_power_high(make):
    m = make(protection=True, delay_s=30, washdata=True)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 1000)
    m.on_tick(20)
    assert m.status is Status.RUNNING
    m.turn_off(30)
    m.on_washdata_state(40, "finished")
    assert m.shutdown_at is None
    assert SwitchPlug(False) not in m.on_tick(100)


def test_washdata_pause_plug_off_keeps_cycle(make):
    m = make(protection=True, reenable_on_external_off=True, washdata=True)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 1000)
    m.on_tick(20)
    m.on_washdata_cycle(25, True)
    m.on_washdata_state(100, "paused")
    acts = m.on_plug(200, PlugState.OFF)
    assert _finished(acts) == []
    assert m.cycle_active
    m.on_plug(500, PlugState.ON)
    acts = m.on_washdata_cycle(3600, False)
    assert _finished(acts)[0].data["duration_s"] == pytest.approx(3575)
    assert m.cycles_total == 1


def test_power_gap_does_not_fabricate_energy(make):
    m = make(min_cycle_s=0)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 1000)
    m.on_tick(20)
    assert m.cycle_active
    m.on_power(30, None)
    m.on_power(3630, 1)
    acts = m.on_tick(3690)  # Band STANDBY bestätigt
    ev = _finished(acts)[0]
    assert ev.data["energy_kwh"] < 0.01


def test_external_off_reenables_during_washdata_cycle(make):
    m = make(protection=True, reenable_on_external_off=True, washdata=True, delay_s=30)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 50)
    m.on_tick(20)
    m.on_washdata_cycle(20, True)
    m.on_power(20, 5)  # Band IDLE, Status nicht mehr RUNNING
    m.on_tick(50)
    assert m.status is Status.IDLE
    assert m.cycle_active
    acts = m.on_plug(60, PlugState.OFF)
    assert SwitchPlug(True) in acts
    assert m.cycle_active
