from core.model import FireEvent, PlugState, Status, SwitchPlug


def _without_cycle_end(acts):
    return [a for a in acts if not (isinstance(a, FireEvent) and a.kind == "cycle_finished")]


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
    assert _without_cycle_end(m_running.on_plug(31, PlugState.OFF)) == []


def test_external_off_reenables(m_running_reenable):
    acts = m_running_reenable.on_plug(30, PlugState.OFF)
    assert SwitchPlug(True) in acts
    assert m_running_reenable.status is Status.RUNNING


def test_external_off_gives_up_after_three(m_running_reenable):
    for t in (30, 31, 32):
        m_running_reenable.on_plug(t, PlugState.OFF)
        m_running_reenable.on_plug(t, PlugState.ON)
    assert _without_cycle_end(m_running_reenable.on_plug(33, PlugState.OFF)) == []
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
    assert _without_cycle_end(m.on_plug(30, PlugState.OFF)) == []
    assert m.status is Status.OFF


def test_auto_off_once_per_standby_phase(m_standby_autooff):
    assert m_standby_autooff.on_tick(400) == [SwitchPlug(False)]


def test_auto_off_respects_lock(m_standby_autooff):
    m_standby_autooff.lock_once(0)
    acts = m_standby_autooff.on_tick(400)
    assert SwitchPlug(False) not in acts
    assert m_standby_autooff.on_tick(800) == []


def test_expired_lock_does_not_block_off(m_running):
    m_running.lock_once(20, 60)
    m_running.set_protection(False)
    assert m_running.turn_off(100) == [SwitchPlug(False)]
    assert not m_running.lock_active


def test_lock_consumed_by_turn_off_during_shutdown(m_running):
    m_running.turn_off(21)
    m_running.lock_once(22)
    assert m_running.turn_off(23) == [FireEvent("shutdown_blocked", {"reason": "one_time_lock"})]
    assert not m_running.lock_active
    assert m_running.status is Status.SHUTTING_DOWN


def test_external_off_counter_resets_after_give_up(m_running_reenable):
    for t in (30, 31, 32):
        m_running_reenable.on_plug(t, PlugState.OFF)
        m_running_reenable.on_plug(t, PlugState.ON)
    assert _without_cycle_end(m_running_reenable.on_plug(33, PlugState.OFF)) == []
    m_running_reenable.on_plug(40, PlugState.ON)
    m_running_reenable.on_power(40, 50)
    m_running_reenable.on_tick(60)
    assert m_running_reenable.status is Status.RUNNING
    assert SwitchPlug(True) in m_running_reenable.on_plug(70, PlugState.OFF)


def test_turn_on_clears_pending_reenable(m_running_reenable):
    m = m_running_reenable
    reenable = [SwitchPlug(True), FireEvent("shutdown_blocked", {"reason": "external_off"})]
    # Three external offs are re-enabled; the plug reports ON again after each one.
    assert m.on_plug(30, PlugState.OFF) == reenable
    assert m.on_plug(31, PlugState.ON) == []
    assert m.on_plug(40, PlugState.OFF) == reenable
    assert m.on_plug(41, PlugState.ON) == []
    # Third re-enable still pending when the user turns on: turn_on resets the counter.
    assert m.on_plug(50, PlugState.OFF) == reenable
    assert m.turn_on(51) == [SwitchPlug(True)]
    # The ON reading after turn_on is processed normally (not swallowed by the pending re-enable).
    assert m.on_plug(52, PlugState.ON) == []
    assert m.status is Status.RUNNING
    # A fourth external off is re-enabled again, so the counter was reset.
    assert m.on_plug(60, PlugState.OFF) == reenable
    assert m.on_plug(61, PlugState.ON) == []
    m.on_power(62, 1)
    m.on_tick(122)
    assert m.status is Status.STANDBY


def test_auto_off_not_rearmed_by_abort(make):
    m = make(protection=True, delay_s=1000, max_wait_s=50, auto_off_s=300)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 1)
    m.on_tick(60)
    assert m.status is Status.STANDBY
    assert m.on_tick(360) == []  # auto off starts a delayed shutdown
    assert m.status is Status.SHUTTING_DOWN
    m.on_tick(410)  # max wait reached: shutdown aborted, back to standby
    assert m.status is Status.STANDBY
    assert SwitchPlug(False) not in m.on_tick(800) + m.on_tick(1500)


def test_auto_off_not_while_power_missing(m_standby_autooff):
    m = m_standby_autooff
    m.on_power(100, None)
    assert m.on_tick(400) == []  # Auto-Off wäre bei 360 fällig gewesen
    assert m.on_tick(1000) == []


def test_auto_off_restarts_after_power_returns(m_standby_autooff):
    m = m_standby_autooff
    m.on_power(100, None)
    m.on_tick(400)
    m.on_power(1000, 1)  # neue Standby-Phase beginnt mit dem bestätigenden Messwert
    assert m.on_tick(1299) == []
    assert m.on_tick(1300) == [SwitchPlug(False)]


def test_power_then_plug_unavailable_no_auto_off(make):
    m = make(washdata=True, auto_off_s=300)
    m.on_plug(0, PlugState.ON)
    m.on_washdata_cycle(0, True)
    m.on_power(0, 1)
    m.on_tick(60)
    assert m.status is Status.STANDBY
    m.on_power(70, None)
    m.on_plug(80, PlugState.UNAVAILABLE)
    m.on_plug(90, PlugState.ON)
    acts = []
    for ts in range(100, 1091, 10):
        acts += m.on_tick(ts)
    assert SwitchPlug(False) not in acts
    assert "power_missing" in m.problems
