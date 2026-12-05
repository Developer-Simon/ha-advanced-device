import pytest
from core.model import FireEvent, PlugState, Status, SwitchPlug


def test_restore_expired_lock_is_off(make):
    m = make()
    m.lock_once(0, 60)
    snap = m.snapshot()
    m2 = make()
    m2.restore(snap, now=100)
    assert not m2.lock_active


def test_restore_running_lock_kept(make):
    m = make()
    m.lock_once(0, 600)
    snap = m.snapshot()
    m2 = make()
    m2.restore(snap, now=100)
    assert m2.lock_active
    assert m2.lock_until == 600


def test_restore_never_switches_off(make):
    m = make(protection=True)
    m.restore({"version": 1}, now=0)
    acts = m.on_plug(0, PlugState.ON) + m.on_power(0, 1) + m.on_tick(1000)
    assert SwitchPlug(False) not in acts
    assert m.status is Status.STANDBY


def test_restore_counters(make):
    m = make(has_power=False, min_cycle_s=0)
    m.on_plug(0, PlugState.ON)
    m.on_plug(3600, PlugState.OFF)
    m.set_price(0.5)
    m.on_plug(3600, PlugState.ON)
    m.on_plug(3700, PlugState.OFF)  # Betriebszeit ohne Sensor, kein Zyklus
    snap = m.snapshot()
    m2 = make(has_power=False, min_cycle_s=0)
    m2.restore(snap, now=4000)
    assert m2.cycles_total == m.cycles_total
    assert m2.operating_s_total == m.operating_s_total == 3700
    assert m2.operating_s_since_maintenance == m.operating_s_since_maintenance


def test_restore_ignores_unknown_version(make):
    m = make()
    m.restore({"version": 2, "cycles_total": 5, "lock_active": True, "lock_until": None}, now=0)
    assert m.cycles_total == 0
    assert not m.lock_active


def test_restore_last_cycle_round_trip(make):
    m = make(min_cycle_s=0, washdata=True)
    m.set_price(0.3)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 1000)
    m.on_tick(20)
    m.on_washdata_cycle(25, True)
    m.on_washdata_cycle(125, False)
    snap = m.snapshot()
    m2 = make(min_cycle_s=0, washdata=True)
    m2.restore(snap, now=200)
    assert m2.last_cycle_duration_s == m.last_cycle_duration_s == 100
    assert m2.last_cycle_end == m.last_cycle_end
    assert m2.last_cycle_energy_kwh == pytest.approx(m.last_cycle_energy_kwh)
    assert m2.last_cycle_cost == m.last_cycle_cost


def test_restore_garbage_fields(make):
    m = make()
    m.restore(
        {
            "version": 1,
            "lock_until": "x",
            "lock_active": True,
            "cycles_total": None,
            "last_cycle": {"end": 5},
            "operating_s_total": "abc",
        },
        now=0,
    )
    assert m.cycles_total == 0
    assert m.last_cycle_end is None
    assert m.operating_s_total == 0


def test_restore_non_dict_is_ignored(make):
    m = make()
    m.restore("garbage", now=0)
    assert m.cycles_total == 0
    assert not m.lock_active


def test_restore_resumes_active_cycle(make):
    m = make(min_cycle_s=0)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 1000)
    m.on_tick(20)  # RUNNING, Zyklus beginnt bei 20
    m.on_power(100, 1000)
    snap = m.snapshot()
    m2 = make(min_cycle_s=0)
    m2.restore(snap, now=200)
    assert m2.cycle_active
    acts = m2.on_plug(200, PlugState.ON) + m2.on_power(200, 1000) + m2.on_tick(220)
    assert FireEvent("cycle_started", {}) not in acts
    m2.on_plug(300, PlugState.OFF)
    assert m2.cycles_total == 1
    assert m2.last_cycle_duration_s == 280  # ab dem ursprünglichen Start bei 20


def test_restore_invalid_cycle_ignored(make):
    m = make(min_cycle_s=0)
    m.restore({"version": 1, "cycle": {"start": "x", "energy_ws": 1}}, now=0)
    assert not m.cycle_active


def test_no_reenable_on_first_plug_reading_after_restore(make):
    # WashData owns the cycle, so the plug reading starts the switch-off check.
    m = make(
        washdata=True,
        protection=True,
        delay_s=30,
        max_wait_s=600,
        has_pre_action=True,
        reenable_on_external_off=True,
    )
    m.on_washdata_cycle(0, True)
    acts = m.on_plug(20, PlugState.OFF)
    assert SwitchPlug(True) not in acts


def test_washdata_cycle_not_persisted(make):
    m = make(washdata=True, min_cycle_s=0)
    m.on_plug(0, PlugState.ON)
    m.on_washdata_cycle(5, True)
    assert m.snapshot()["cycle"] is None
    m2 = make(washdata=True, min_cycle_s=0)
    m2.restore({"version": 1, "cycle": {"start": 5, "energy_ws": 0.0}}, now=10)
    assert not m2.cycle_active
