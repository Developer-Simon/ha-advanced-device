"""Mapping of config entry data and options to MachineConfig."""

from custom_components.advanced_device.config_mapping import build_machine_config
from custom_components.advanced_device.core.profiles import PROFILES

POWER = "sensor.washer_power"


def test_profile_fallback_when_options_missing():
    config = build_machine_config(
        {"switch_entity": "switch.x", "power_entity": POWER},
        {"profile": "washing_machine"},
    )
    expected = PROFILES["washing_machine"]

    assert config.has_power is True
    assert config.power == expected.power
    assert config.min_cycle_s == expected.min_cycle_s
    assert config.protection is True


def test_option_overrides_profile_per_field():
    config = build_machine_config(
        {"switch_entity": "switch.x", "power_entity": POWER},
        {"profile": "washing_machine", "standby_w": 4.0},
    )

    assert config.power.standby_w == 4.0
    assert config.power.idle_s == PROFILES["washing_machine"].power.idle_s


def test_lock_default_minutes_become_seconds():
    config = build_machine_config(
        {"switch_entity": "switch.x", "power_entity": POWER},
        {"profile": "generic", "lock_default_min": 15, "delay_s": 30, "max_wait_s": 600},
    )

    assert config.one_time_lock_default_s == 900
    assert config.delay_s == 30
    assert config.max_wait_s == 600


def test_lock_default_is_60_minutes_when_unset():
    config = build_machine_config({"switch_entity": "switch.x"}, {"profile": "generic"})

    assert config.one_time_lock_default_s == 3600


def test_no_power_forces_protection_off():
    config = build_machine_config(
        {"switch_entity": "switch.x"},
        {"profile": "washing_machine", "protection": True},
    )

    assert config.has_power is False
    assert config.protection is False


def test_pre_action_flag():
    with_action = build_machine_config(
        {"switch_entity": "switch.x"},
        {"profile": "generic", "pre_action": "script.unlock"},
    )
    without = build_machine_config({"switch_entity": "switch.x"}, {"profile": "generic"})

    assert with_action.has_pre_action is True
    assert without.has_pre_action is False


def test_auto_off_and_max_cycle_minutes_become_seconds():
    config = build_machine_config(
        {"switch_entity": "switch.x", "power_entity": POWER},
        {"profile": "generic", "auto_off_min": 30, "max_cycle_min": 90, "maintenance_h": 100},
    )

    assert config.auto_off_s == 1800
    assert config.max_cycle_s == 5400
    assert config.maintenance_interval_h == 100


def test_cycle_timers_stay_off_without_power():
    config = build_machine_config(
        {"switch_entity": "switch.x"},
        {"profile": "generic", "auto_off_min": 30, "max_cycle_min": 90},
    )

    assert config.auto_off_s == 0
    assert config.max_cycle_s == 0


def test_auto_off_stays_off_when_not_configured():
    config = build_machine_config(
        {"switch_entity": "switch.x", "power_entity": POWER},
        {"profile": "washing_machine"},
    )

    assert config.auto_off_s == 0
