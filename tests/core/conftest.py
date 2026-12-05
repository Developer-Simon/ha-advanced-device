import dataclasses

import pytest
from core.model import MachineConfig, PowerConfig
from core.state_machine import DeviceMachine


@pytest.fixture
def cfg() -> MachineConfig:
    return MachineConfig(has_power=True, power=PowerConfig(2, 60, 30, 10, 20, 0))


@pytest.fixture
def make(cfg):
    def _make(**overrides) -> DeviceMachine:
        return DeviceMachine(dataclasses.replace(cfg, **overrides), now=0)

    return _make
