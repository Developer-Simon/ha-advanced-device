---
title: Configuration
nav_order: 2
---

# Configuration

Add the integration under **Settings → Devices & Services → Add Integration → Advanced Device**. Each config entry is one plug and creates one device.

Steps that do not apply are skipped. Without a power sensor, the power and shutdown-lock steps are not shown, and the auto-off and cycle-limit fields are hidden.

## Add device (`user`)

<img src="assets/AddDeviceDialog.png" alt="Add device dialog" width="360">

| Field | Required | Default | Notes |
|---|---|---|---|
| Name | yes | | Name of the new device. Also the name of the main switch. |
| Device profile | yes | Generic | Starting values for the following steps. See [Profiles](#profiles). |
| Plug switch | yes | | A `switch` entity. |
| Power sensor | no | | A `sensor` with device class `power`. Without it, only on and off are tracked. |
| Hide original switch | yes | on | Hides the plug's original switch. Restored when the entry is removed. |

## Power thresholds (`power`, only with a power sensor)

<img src="assets/PowerThresholdDialog.png" alt="Power thresholds dialog" width="360">

| Field | Unit | Default | Meaning |
|---|---|---|---|
| Standby threshold | W | from profile | Below this power the device counts as standby once the standby duration is reached. Must not be above the running threshold. |
| Standby duration | s | from profile | How long the power must stay below the standby threshold. |
| Idle duration | s | from profile | How long the power must stay in the idle band before the status becomes `idle`. |
| Running threshold | W | from profile | Above this power the device counts as running once the running duration is reached. |
| Running duration | s | from profile | How long the power must stay above the running threshold. |
| Smoothing window | s | from profile | Moving average over this window. 0 uses the raw value. |

Validation: the standby threshold must not be above the running threshold.

## Shutdown lock (`protection`, only with a power sensor)

<img src="assets/ShutdownLockDialog.png" alt="Shutdown lock dialog" width="360">

| Field | Unit | Default | Meaning |
|---|---|---|---|
| Enable shutdown lock | | from profile | A switch-off waits until the device is in standby. |
| Action before switching off | | none | Optional. A `script`, `button` or `input_button` entity. It runs when a switch-off is requested, before waiting for standby. |
| Delay from standby to off | s | 0 | Extra wait after standby is reached. |
| Maximum wait | s | 0 | Longest time a switch-off waits for standby. 0 waits without limit. |
| Switch back on after external off | | off | See [Re-enable after external off](behaviour.md#re-enable-after-external-off). |
| Default expiry of one-time lock | min | 60 | Default duration of a one-time lock. 0 means no expiry: the lock ends only when a switch-off uses it up, or when it is turned off manually. |

Validation: the shutdown lock needs a standby threshold above 0 W.

## Extras (`extras`)

<img src="assets/ExtrasDialog.png" alt="Extras dialog" width="360">

| Field | Unit | Default | Meaning |
|---|---|---|---|
| Electricity price sensor | | none | Optional `sensor` or `input_number` with the price per kWh. Enables the last cycle cost sensor. |
| Auto-off after standby | min | from profile | Switches the plug off after this long in uninterrupted standby. 0 disables it. The washing machine, dryer and dishwasher profiles default to 0, because these appliances can wait in standby during a delayed start. |
| Maximum cycle duration | min | 0 | A longer cycle sets the problem sensor. 0 disables it. |
| Maintenance interval | operating hours | 0 | Reminder interval. 0 disables the reminder. |
| WashData device | | none | Only shown if `ha_washdata` is installed. See [WashData](behaviour.md#washdata). |
| Icon per status | | from profile | One icon for each of the eight statuses. |

## Options and reconfigure

- **Configure** (options flow) changes profile, hide-original, thresholds, shutdown lock, extras and icons. The steps are the same as above, prefilled with the stored values.
  - Changing the profile alone only stores the new profile key.
  - **Apply profile values to thresholds and protection** overwrites thresholds and the shutdown lock with the profile's values. It is off by default.
- **Reconfigure** changes the plug switch and the power sensor. The device is reloaded afterwards.

## Profiles

Profiles set starting values. All values can be changed afterwards.

| Profile | Standby (W / s) | Idle (s) | Running (W / s) | Smoothing (s) | Min. cycle | Shutdown lock | Auto-off |
|---|---|---|---|---|---|---|---|
| Generic | 1.0 / 60 | 120 | 10.0 / 30 | 10 | 1 min | no | off |
| Washing machine | 2.5 / 300 | 600 | 15.0 / 60 | 30 | 10 min | yes | off |
| Dryer | 1.5 / 300 | 300 | 100.0 / 60 | 30 | 10 min | yes | off |
| Dishwasher | 1.0 / 300 | 300 | 30.0 / 60 | 30 | 15 min | yes | off |
| PC | 5.0 / 60 | 600 | 40.0 / 30 | 20 | 1 min | no | off |
| TV | 3.0 / 60 | 300 | 80.0 / 60 | 30 | 5 min | no | off |
| Printer | 1.0 / 120 | 300 | 20.0 / 10 | 5 | 30 s | no | 15 min |
| Coffee machine | 0.5 / 60 | 180 | 800.0 / 30 | 10 | 1 min | no | 30 min |

Washing machine, dryer and dishwasher have auto-off off by default, because a delayed start looks like standby and would be cut off.

The values are starting points based on typical consumption, not measurements. Measurements from real devices are welcome through the "Device profile" issue template.
