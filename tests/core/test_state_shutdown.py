import pytest
from core.model import FireEvent, PlugState, PowerConfig, RunPreAction, Status, SwitchPlug


def test_off_without_protection_is_immediate(make):
    m = make()
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 50)
    m.on_tick(20)
    assert m.turn_off(30) == [SwitchPlug(False)]


def test_off_in_standby_waits_delay_no_pre_action(m_standby):
    acts = m_standby.turn_off(100)
    assert RunPreAction() not in acts
    assert m_standby.shutdown_at == 130
    assert m_standby.on_tick(130) == [SwitchPlug(False)]


def test_off_while_running_runs_pre_action_and_waits(m_running):
    assert m_running.turn_off(30) == [RunPreAction()]
    assert m_running.status is Status.SHUTTING_DOWN
    m_running.on_power(40, 1)
    m_running.on_tick(100)  # standby bestätigt bei 100
    assert m_running.shutdown_at == 130
    assert m_running.on_tick(130) == [SwitchPlug(False)]


def test_max_wait_aborts_without_switching(m_running):
    m_running.turn_off(30)
    acts = m_running.on_tick(630)
    assert SwitchPlug(False) not in acts
    assert FireEvent("shutdown_aborted", {}) in acts
    assert m_running.status is Status.RUNNING


def test_power_rises_during_delay_cancels_timer(m_standby):
    m_standby.turn_off(100)
    m_standby.on_power(101, 50)
    m_standby.on_tick(121)
    assert m_standby.shutdown_at is None
    assert m_standby.status is Status.SHUTTING_DOWN


def test_power_lost_during_delay_cancels_timer(m_standby):
    m_standby.turn_off(100)
    m_standby.on_power(110, None)
    assert m_standby.shutdown_at is None
    assert m_standby.on_tick(130) == []


def test_turn_on_cancels_shutdown(m_running):
    m_running.turn_off(30)
    assert m_running.turn_on(40) == []
    assert m_running.status is Status.RUNNING


def test_is_on_during_shutting_down_plug_untouched(m_running):
    assert SwitchPlug(False) not in m_running.turn_off(30)


def test_set_protection_rejects_standby_zero(make):
    m = make(power=PowerConfig(0, 60, 30, 10, 20, 0))
    with pytest.raises(ValueError, match="protection_needs_standby"):
        m.set_protection(True)


def test_turn_on_after_off_sent_clears_expect_off(m_standby):
    assert m_standby.turn_off(100) == []
    assert m_standby.on_tick(130) == [SwitchPlug(False)]
    assert m_standby.turn_on(140) == [SwitchPlug(True)]
    assert m_standby.turn_off(150) == []
    assert m_standby.shutdown_at == 180
    m_standby.on_power(155, 50)
    m_standby.on_tick(175)
    assert m_standby.shutdown_at is None
    assert SwitchPlug(False) not in m_standby.on_tick(180)


def test_turn_on_while_off_in_flight_switches_back_on(m_standby):
    m_standby.turn_off(100)
    m_standby.on_tick(130)
    assert m_standby.turn_on(131) == [SwitchPlug(True)]


def test_no_shutdown_when_power_lost_with_pending_standby(m_running):
    m = m_running
    m.turn_off(30)
    m.on_power(40, 1)  # Standby-Kandidat, frühestens bestätigt bei 100
    m.on_power(50, None)  # Messwert weg
    acts = []
    for ts in range(100, 1001, 10):
        acts += m.on_tick(ts)
    assert SwitchPlug(False) not in acts
    assert m.shutdown_at is None


def test_turn_off_with_power_missing_takes_running_path(m_standby):
    m = m_standby
    m.on_power(50, None)
    assert m.turn_off(60) == [RunPreAction()]
    assert m.status is Status.SHUTTING_DOWN
    assert m.shutdown_at is None


def test_switch_failure_aborts_shutdown(m_standby):
    m = m_standby
    assert m.turn_off(100) == []
    assert m.on_tick(130) == [SwitchPlug(False)]
    acts = m.on_switch_failed(131, False)
    assert FireEvent("shutdown_aborted", {"reason": "switch_failed"}) in acts
    assert m.status is Status.STANDBY
    assert m.shutdown_at is None
    assert m.on_tick(500) == []
