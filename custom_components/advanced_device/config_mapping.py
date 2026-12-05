"""Map config entry data and options to the core MachineConfig."""

from collections.abc import Mapping

from .const import (
    CONF_AUTO_OFF_MIN,
    CONF_DELAY_S,
    CONF_IDLE_S,
    CONF_LOCK_DEFAULT_MIN,
    CONF_MAINTENANCE_H,
    CONF_MAX_CYCLE_MIN,
    CONF_MAX_WAIT_S,
    CONF_POWER_ENTITY,
    CONF_PRE_ACTION,
    CONF_PROFILE,
    CONF_PROTECTION,
    CONF_REENABLE,
    CONF_RUNNING_S,
    CONF_RUNNING_W,
    CONF_SMOOTHING_S,
    CONF_STANDBY_S,
    CONF_STANDBY_W,
    CONF_WASHDATA_ENTRY,
    DEFAULT_LOCK_DEFAULT_MIN,
)
from .core.model import MachineConfig, PowerConfig
from .core.profiles import get_profile


def build_machine_config(data: Mapping, options: Mapping) -> MachineConfig:
    """Build a MachineConfig from entry data and options.

    Power fields fall back to the selected profile. Protection is forced off
    when the device has no power sensor. WashData is requested by the
    washdata_entry option; the runtime drops it if the entry is missing.
    """
    has_power = bool(data.get(CONF_POWER_ENTITY))
    profile = get_profile(options.get(CONF_PROFILE, "generic"))
    defaults = profile.power

    power = PowerConfig(
        standby_w=float(options.get(CONF_STANDBY_W, defaults.standby_w)),
        standby_s=float(options.get(CONF_STANDBY_S, defaults.standby_s)),
        idle_s=float(options.get(CONF_IDLE_S, defaults.idle_s)),
        running_w=float(options.get(CONF_RUNNING_W, defaults.running_w)),
        running_s=float(options.get(CONF_RUNNING_S, defaults.running_s)),
        smoothing_s=float(options.get(CONF_SMOOTHING_S, defaults.smoothing_s)),
    )

    protection = bool(options.get(CONF_PROTECTION, profile.protection)) and has_power

    # Auto-off and max cycle need a power sensor; without one they stay off.
    auto_off_min = float(options.get(CONF_AUTO_OFF_MIN, 0))
    max_cycle_min = float(options.get(CONF_MAX_CYCLE_MIN, 0))

    return MachineConfig(
        has_power=has_power,
        power=power,
        protection=protection,
        delay_s=float(options.get(CONF_DELAY_S, 0)),
        max_wait_s=float(options.get(CONF_MAX_WAIT_S, 0)),
        reenable_on_external_off=bool(options.get(CONF_REENABLE, False)),
        one_time_lock_default_s=float(options.get(CONF_LOCK_DEFAULT_MIN, DEFAULT_LOCK_DEFAULT_MIN))
        * 60,
        has_pre_action=bool(options.get(CONF_PRE_ACTION)),
        min_cycle_s=profile.min_cycle_s,
        auto_off_s=auto_off_min * 60 if has_power else 0,
        max_cycle_s=max_cycle_min * 60 if has_power else 0,
        maintenance_interval_h=float(options.get(CONF_MAINTENANCE_H, 0)),
        washdata=bool(options.get(CONF_WASHDATA_ENTRY)),
    )
