---
title: Entities
nav_order: 3
---

# Entities

A configured device with a power sensor, shown with German entity names:

<img src="assets/ConfiguredDevice.png" alt="Device page of a configured Advanced Device" width="640">

All entities belong to the device of the config entry. Entity IDs are derived from the device name.

| Key | Platform | Condition | Notes |
|---|---|---|---|
| `main` | `switch` | always | Main switch, named after the device. Follows the plug, including during `shutting_down`. |
| `status` | `sensor` | always | Enum sensor with the states listed below. |
| `one_time_lock` | `switch` | always | One-time lock. |
| `one_time_lock_until` | `sensor` | always | Timestamp of the lock expiry. Empty when the lock is off or has no expiry. |
| `force_off` | `button` | always | Switches off now, ignoring the one-time lock. |
| `protection` | `switch` | power sensor | Shutdown lock (configuration category). |
| `shutdown_at` | `sensor` | power sensor | Timestamp of the planned shutdown. |
| `running` | `binary_sensor` | power sensor | On while a cycle is active. |
| `problem` | `binary_sensor` | power sensor | Device class `problem`. The reasons are in the `reasons` attribute. |
| `last_cycle_duration` | `sensor` | power sensor | Duration of the last cycle. |
| `last_cycle_energy` | `sensor` | power sensor | Energy of the last cycle. |
| `last_cycle_cost` | `sensor` | power sensor and price sensor | Cost of the last cycle. |
| `last_cycle_end` | `sensor` | power sensor | Timestamp of the end of the last cycle. |
| `cycles` | `sensor` | power sensor | Number of cycles (`total_increasing`). |
| `operating_hours` | `sensor` | always | Total operating hours (diagnostic). |
| `operating_hours_since_maintenance` | `sensor` | always | Operating hours since the last maintenance reset (diagnostic). |
| `maintenance_due` | `binary_sensor` | maintenance interval above 0 | On when the maintenance interval is reached. |
| `reset_maintenance` | `button` | maintenance interval above 0 | Resets the maintenance counter (configuration category). |
| `washdata_program` | `sensor` | WashData device | Mirrors the WashData program. |
| `washdata_time_remaining` | `sensor` | WashData device | Mirrors the WashData time remaining. |
| `washdata_progress` | `sensor` | WashData device | Mirrors the WashData progress. |

Operating hours count the time in `running` when a power sensor is set. Without a power sensor, they count the time the plug is on.

## Status values

The `status` sensor reports one of these states.

| State | Meaning |
|---|---|
| `off` | The plug is off. |
| `starting` | The plug is on, but the power has not been classified yet. |
| `on` | The plug is on and no standby threshold is used (no power sensor, or standby threshold 0). |
| `standby` | Smoothed power is below the standby threshold for at least the standby duration. |
| `idle` | Smoothed power is between the standby and running thresholds for at least the idle duration. |
| `running` | Smoothed power is at or above the running threshold for at least the running duration. |
| `shutting_down` | A switch-off was requested and is waiting for standby, the delay, or the pre-action. |
| `unavailable` | The plug switch is unavailable. |

If the power sensor becomes unavailable, the status keeps its last value and the problem sensor reports `power_missing`. The integration does not switch the plug off on its own in this case: auto-off does not fire, and a pending shutdown is not completed until power data returns. A switch-off you request still follows the shutdown lock. If the lock is on, it waits for power data.

If the plug switch becomes unavailable, the status is `unavailable`, but a running cycle is kept. When the plug is on again, the status comes from the power data. Switching the plug off ends the cycle, unless WashData owns the cycle.
