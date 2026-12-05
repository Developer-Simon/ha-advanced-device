import dataclasses

import pytest
from core.model import MachineConfig, PlugState, PowerConfig, Status
from core.state_machine import DeviceMachine


@pytest.fixture
def cfg() -> MachineConfig:
    return MachineConfig(has_power=True, power=PowerConfig(2, 60, 30, 10, 20, 0))


@pytest.fixture
def make(cfg):
    def _make(**overrides) -> DeviceMachine:
        return DeviceMachine(dataclasses.replace(cfg, **overrides), now=0)

    return _make


@pytest.fixture
def m_running(make) -> DeviceMachine:
    m = make(protection=True, delay_s=30, max_wait_s=600, has_pre_action=True)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 50)
    m.on_tick(20)
    assert m.status is Status.RUNNING
    return m


@pytest.fixture
def m_standby(make) -> DeviceMachine:
    m = make(protection=True, delay_s=30, max_wait_s=600, has_pre_action=True)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 1)
    m.on_tick(60)
    assert m.status is Status.STANDBY
    return m


@pytest.fixture
def m_running_reenable(make) -> DeviceMachine:
    m = make(
        protection=True,
        delay_s=30,
        max_wait_s=600,
        has_pre_action=True,
        reenable_on_external_off=True,
    )
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 50)
    m.on_tick(20)
    assert m.status is Status.RUNNING
    return m


@pytest.fixture
def m_standby_autooff(make) -> DeviceMachine:
    m = make(auto_off_s=300)
    m.on_plug(0, PlugState.ON)
    m.on_power(0, 1)
    m.on_tick(60)
    assert m.status is Status.STANDBY
    return m
