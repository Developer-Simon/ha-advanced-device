<img src="https://raw.githubusercontent.com/Developer-Simon/ha-advanced-device/main/custom_components/advanced_device/brand/icon.png" alt="Advanced Device icon" width="88" align="right">

# Advanced Device

A Home Assistant custom integration that turns a switchable power plug with a power sensor into its own smart device for the appliance plugged into it, such as a washing machine, PC, TV or printer.

## Concept

Each configured plug becomes one Home Assistant device with its own entities. The plug's original switch is hidden, and the new device is the one you control. Status, shutdown protection, cycles and maintenance are tracked and exposed by the integration itself, not written as attributes into entities owned by other integrations.

The focus is on **control, status and protection**. It is not a program recognition engine. For detecting washing programs, remaining time and cycle phases, use [WashData](https://github.com/3dg1luk43/ha_washdata), which this integration can be linked to.

## Features

- **Status from power.** `off`, `starting`, `on`, `standby`, `idle`, `running`, `shutting_down` and `unavailable`, derived from smoothed power with configurable thresholds and durations.
- **Shutdown lock.** A switch-off waits until the appliance is in standby. An optional action runs first (for example a script that enables the appliance's own shutdown), and a delay and maximum wait can be set.
- **Re-enable after external off.** If the plug is switched off by something other than this integration while the device is running, it is switched back on, up to three times. This needs the shutdown lock to be on and the option **Switch back on after external off** to be enabled.
- **One-time lock.** Blocks the next switch-off once, with an optional expiry. Useful for a nightly "everything off" automation.
- **Cycles and statistics.** Start and end of each run, with duration, energy and cost (when a price sensor is set).
- **Auto-off.** Switches the plug off after a configurable time in standby.
- **Device profiles.** Starting values for common appliance types.
- **Problem and maintenance.** A problem sensor for a missing power sensor or an overlong cycle, and operating hours with a maintenance reminder.
- **Automation hooks.** Events, device triggers and actions for use in automations.
- **Fully configurable in the UI.** German and English translations.

## Installation

[![Open your Home Assistant instance and open this repository in the HACS Integration category.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Developer-Simon&repository=ha-advanced-device&category=integration)

1. In HACS, open **Custom repositories** and add `https://github.com/Developer-Simon/ha-advanced-device` with category **Integration**.
2. Search for **Advanced Device** in HACS and download it.
3. Restart Home Assistant.

## Setup

1. Go to **Settings → Devices & Services → Add Integration** and search for **Advanced Device**.
2. **Device:** enter a name, choose a profile, select the plug switch and, optionally, the power sensor. Keep "Hide original switch" enabled to use only this integration's switch.
3. **Power thresholds:** only if a power sensor is set. Values are prefilled from the profile.
4. **Shutdown lock:** optional. Requires a standby threshold above 0 W.
5. **Extras:** price sensor, auto-off, maximum cycle duration, maintenance interval, WashData link and status icons.

Every option except the plug switch and power sensor can be changed later under **Configure**. The plug switch and power sensor are changed under **Reconfigure**.

Without a power sensor, the device only tracks on and off. Shutdown lock, cycles and power-based functions are not available.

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

## WashData

[WashData](https://github.com/3dg1luk43/ha_washdata) (`ha_washdata`) detects cycles and programs. If you select a WashData device under **Extras**:

- Cycles and cycle events follow WashData instead of this integration's own thresholds.
- The shutdown lock is released only when WashData reports `finished`, `clean`, `off` or `idle`. It is never released while WashData reports `running`, `paused`, `user_paused`, `ending` or `anti_wrinkle`.
- Program, time remaining and progress sensors are added to the device and mirror WashData.

**Recommendation:** in WashData, use the **original plug switch** (the one this integration hides) as the pause/resume switch, not the Advanced Device switch. Pausing turns the plug off from outside this integration. While WashData reports a pause, the integration tolerates that off and does not switch the plug back on.

If the linked WashData device is removed or not loaded, the coupling is inactive, a repair issue is shown, and the integration uses its own logic. Setup does not fail. After WashData is loaded again, reload the Advanced Device entry or restart Home Assistant.

**Program detection?** Use WashData. This integration does not recognise programs.

## Documentation

- [Reference: configuration, entities, events, actions and triggers](docs/integration.md)
- [Migrating from the blueprint](docs/migration-from-blueprint.md)

## Built with AI

This integration was written with AI assistance and is reviewed and maintained by [@Developer-Simon](https://github.com/Developer-Simon). See the [AI disclaimer](AI-DISCLAIMER.md) for details and for the disclosure rules that apply to contributions.

## License

MIT. See [LICENSE](LICENSE).
