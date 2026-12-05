from core.model import FireEvent, PlugState, Status, SwitchPlug


def test_lock_consumed_by_turn_off(m_running):
    m_running.lock_once(0)
    acts = m_running.turn_off(10)
    assert acts == [FireEvent("shutdown_blocked", {"reason": "one_time_lock"})]
    assert not m_running.lock_active


def test_lock_default_expiry(make):
    m = make(one_time_lock_default_s=3600)
    m.lock_once(0)
    assert m.lock_until == 3600


def test_lock_zero_has_no_expiry(make):
    m = make(one_time_lock_default_s=0)
    m.lock_once(0)
    assert m.lock_until is None and m.lock_active


def test_lock_custom_duration_expires(make):
    m = make()
    m.lock_once(0, 60)
    m.on_tick(60)
    assert not m.lock_active


def test_force_off_ignores_lock(m_running):
    m_running.lock_once(0)
    assert m_running.force_off(1) == [SwitchPlug(False)]
    assert not m_running.lock_active


def test_own_off_is_not_external(m_running):
    m_running.set_protection(False)
    m_running.turn_off(30)
    assert m_running.on_plug(31, PlugState.OFF) == []


def test_external_off_reenables(m_running_reenable):
    acts = m_running_reenable.on_plug(30, PlugState.OFF)
    assert SwitchPlug(True) in acts
    assert m_running_reenable.status is Status.RUNNING


def test_external_off_gives_up_after_three(m_running_reenable):
    for t in (30, 31, 32):
        m_running_reenable.on_plug(t, PlugState.OFF)
        m_running_reenable.on_plug(t, PlugState.ON)
    assert m_running_reenable.on_plug(33, PlugState.OFF) == []
    assert m_running_reenable.status is Status.OFF


def test_external_off_tolerated_when_washdata_paused(make):
    m = make(
        protection=True,
        delay_s=30,
        max_wait_s=600,
        reenable_on_external_off=True,
        washdata=True,
    )
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 50)
    m.on_tick(20)
    assert m.status is Status.RUNNING
    m.on_washdata_state(25, "paused")
    assert m.on_plug(30, PlugState.OFF) == []
    assert m.status is Status.OFF


def test_auto_off_once_per_standby_phase(m_standby_autooff):
    assert m_standby_autooff.on_tick(400) == [SwitchPlug(False)]


def test_auto_off_respects_lock(m_standby_autooff):
    m_standby_autooff.lock_once(0)
    acts = m_standby_autooff.on_tick(400)
    assert SwitchPlug(False) not in acts
    assert m_standby_autooff.on_tick(800) == []
