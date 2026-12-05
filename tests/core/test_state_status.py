from core.model import PlugState, PowerConfig, Status


def test_plug_off_is_off(make):
    m = make()
    m.on_plug(0, PlugState.OFF)
    assert m.status is Status.OFF


def test_plug_unavailable(make):
    m = make()
    m.on_plug(0, PlugState.UNAVAILABLE)
    assert m.status is Status.UNAVAILABLE


def test_on_then_starting_then_running(make):
    m = make()
    m.on_plug(0, PlugState.ON)
    assert m.status is Status.STARTING
    m.on_power(0, 50)
    assert m.next_wakeup() == 20
    m.on_tick(20)
    assert m.status is Status.RUNNING


def test_idle_after_idle_duration(make):
    m = make()
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 5)
    m.on_tick(30)
    assert m.status is Status.IDLE


def test_standby_after_standby_duration(make):
    m = make()
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 1)
    m.on_tick(59)
    assert m.status is Status.STARTING
    m.on_tick(60)
    assert m.status is Status.STANDBY


def test_no_power_sensor_is_on(make):
    m = make(has_power=False)
    m.on_plug(0, PlugState.ON)
    assert m.status is Status.ON


def test_standby_zero_starts_on(make):
    m = make(power=PowerConfig(0, 60, 30, 10, 20, 0))
    m.on_plug(0, PlugState.ON)
    assert m.status is Status.ON


def test_power_unavailable_keeps_status(make):
    m = make()
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 50)
    m.on_tick(20)
    m.on_power(25, None)
    assert m.status is Status.RUNNING


def test_plug_off_resets_classifier(make):
    m = make()
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 50)
    m.on_plug(10, PlugState.OFF)
    m.on_plug(11, PlugState.ON)
    assert m.status is Status.STARTING


def test_smoothing_settles_without_new_samples(make):
    m = make(power=PowerConfig(2, 60, 30, 10, 20, 60))
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 1000)
    m.on_tick(100)
    assert m.status is Status.RUNNING
    m.on_power(200, 1)

    now = m.next_wakeup()
    while now is not None and now <= 400 and m.status is not Status.STANDBY:
        m.on_tick(now)
        now = m.next_wakeup()

    assert m.status is Status.STANDBY


def test_plug_unavailable_blip_keeps_cycle(make):
    m = make(min_cycle_s=0)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 50)
    m.on_tick(20)
    assert m.status is Status.RUNNING
    assert m.cycle_active
    acts = m.on_plug(100, PlugState.UNAVAILABLE)
    assert m.cycle_active
    assert all(getattr(a, "kind", None) != "cycle_finished" for a in acts)
    assert m.on_plug(110, PlugState.ON) == []
    assert m.status is Status.RUNNING
    assert m.cycle_active
