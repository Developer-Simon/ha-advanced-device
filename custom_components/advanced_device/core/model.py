"""Shared core types for Advanced Device. Must not import Home Assistant."""

from dataclasses import dataclass
from enum import StrEnum


class Status(StrEnum):
    OFF = "off"
    STARTING = "starting"
    ON = "on"
    STANDBY = "standby"
    IDLE = "idle"
    RUNNING = "running"
    SHUTTING_DOWN = "shutting_down"
    UNAVAILABLE = "unavailable"


class PlugState(StrEnum):
    ON = "on"
    OFF = "off"
    UNAVAILABLE = "unavailable"


class Band(StrEnum):
    STANDBY = "standby"
    IDLE = "idle"
    RUNNING = "running"


@dataclass(frozen=True)
class PowerConfig:
    standby_w: float
    standby_s: float
    idle_s: float
    running_w: float
    running_s: float
    smoothing_s: float


@dataclass(frozen=True)
class MachineConfig:
    has_power: bool
    power: PowerConfig
    protection: bool = False
    delay_s: float = 0
    max_wait_s: float = 0  # 0 = unbegrenzt
    reenable_on_external_off: bool = False
    one_time_lock_default_s: float = 3600  # 0 = nur durch Verbrauch
    has_pre_action: bool = False
    auto_off_s: float = 0
    max_cycle_s: float = 0
    min_cycle_s: float = 0
    maintenance_interval_h: float = 0
    washdata: bool = False


@dataclass(frozen=True)
class SwitchPlug:
    on: bool


@dataclass(frozen=True)
class RunPreAction:
    pass


@dataclass(frozen=True)
class FireEvent:
    # ohne Präfix: "cycle_started", "cycle_finished", "shutdown_blocked", "shutdown_aborted"
    kind: str
    data: dict


Action = SwitchPlug | RunPreAction | FireEvent
