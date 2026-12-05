<img src="https://raw.githubusercontent.com/Developer-Simon/ha-advanced-device/main/custom_components/advanced_device/brand/icon.png" alt="Advanced Device icon" width="96" align="right">

# Advanced Device

Your washing machine, PC or TV gets its own device in Home Assistant, built from the smart plug it is plugged into.

Advanced Device reads the plug's power draw and tells you whether the appliance is off, in standby or running. It counts every run with its duration, energy and cost. When you switch the plug off, it can wait until the appliance has actually finished, so a nightly "everything off" automation no longer cuts a dishwasher mid-cycle or a PC mid-update.

<img src="https://raw.githubusercontent.com/Developer-Simon/ha-advanced-device/main/docs/assets/AddDeviceDialog.png" alt="Add device dialog in Home Assistant" width="380">

## What you get

- A status sensor for the appliance (`off`, `standby`, `idle`, `running` and a few states in between), worked out from smoothed power with thresholds you can tune.
- A shutdown lock. A switch-off waits for standby and can run a script first, for example one that shuts a PC down cleanly.
- A one-time lock that lets one device skip the next switch-off.
- Optionally, the plug switches back on if something else turns it off while the appliance is running.
- Duration, energy and cost of each cycle, plus operating hours and a maintenance reminder.
- A problem sensor for a missing power sensor or a cycle that runs too long.
- Auto-off after a set time in standby.
- Profiles with starting values for washing machines, dryers, dishwashers, PCs, TVs, printers and coffee machines.
- Events, device triggers and actions for your automations.
- Setup and options in the UI, in English and German.

The original plug switch is hidden, so the new device is the only one you control. Program detection is not part of this integration. For washing programs and remaining time, link a [WashData](https://github.com/3dg1luk43/ha_washdata) device; Advanced Device then follows its cycles.

The device page after setup, here with German entity names:

<img src="https://raw.githubusercontent.com/Developer-Simon/ha-advanced-device/main/docs/assets/ConfiguredDevice.png" alt="Device page of a configured Advanced Device" width="640">

## Installation

[![Open your Home Assistant instance and open this repository in the HACS Integration category.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Developer-Simon&repository=ha-advanced-device&category=integration)

1. In HACS, open **Custom repositories** and add `https://github.com/Developer-Simon/ha-advanced-device` with category **Integration**.
2. Search for **Advanced Device** in HACS and download it.
3. Restart Home Assistant.

Then go to **Settings → Devices & Services → Add Integration** and pick **Advanced Device**. Setup takes up to four short dialogs. Without a power sensor the device only tracks on and off, and the power-based functions are left out.

## Documentation

The [documentation](https://developer-simon.github.io/ha-advanced-device/) walks through every setup dialog with screenshots and lists everything the integration creates:

- [Configuration](https://developer-simon.github.io/ha-advanced-device/configuration.html): setup dialogs, options and device profiles
- [Entities](https://developer-simon.github.io/ha-advanced-device/entities.html): entities and status values
- [Events and actions](https://developer-simon.github.io/ha-advanced-device/events-actions.html): events, actions and device triggers
- [Behaviour](https://developer-simon.github.io/ha-advanced-device/behaviour.html): switch-off sequence, locks, persistence and WashData

Measurements from real appliances help improve the profiles. Send them through the "Device profile" issue template.

## Built with AI

This integration was written with AI assistance and is reviewed and maintained by [@Developer-Simon](https://github.com/Developer-Simon). See the [AI disclaimer](AI-DISCLAIMER.md) for details and for the disclosure rules that apply to contributions.

## License

MIT. See [LICENSE](LICENSE).
