# Migrating from the blueprint

The Advanced Device integration replaces the blueprint "🔝 Advanced devices" (`template.yaml`, kept for reference as [`blueprint-template.yaml`](blueprint-template.yaml)). The blueprint wrote status and icons as attributes onto a template switch and relied on the `python_script` helper. The integration owns its entities, so none of that is needed.

Set up the integration first, then remove the blueprint automation.

## Input mapping

Each blueprint input maps to a setting of the integration. The setting is in the step named in the last column.

| Blueprint input | Advanced Device setting | Step |
|---|---|---|
| `input_switch_state` (Status switch) | Plug switch | Add device |
| `input_switch_action` (Action switch) | not needed; the integration switches the plug directly | |
| `input_power_entity` (Power sensor) | Power sensor | Add device |
| `input_power_standby_threshold` | Standby threshold (W) | Power thresholds |
| `input_power_standby_duration` | Standby duration (s) | Power thresholds |
| `input_power_running_threshold` | Running threshold (W) | Power thresholds |
| `input_power_running_duration` | Running duration (s) | Power thresholds |
| (uses the running duration) | Idle duration (s), new own field | Power thresholds |
| (not in the blueprint) | Smoothing window (s) | Power thresholds |
| `input_icon_on` | Icon: on | Extras |
| `input_icon_off` | Icon: off | Extras |
| `input_icon_running` | Icon: running | Extras |
| `input_icon_unavailable` | Icon: unavailable | Extras |
| `input_bool_protect_shutdown` | Enable shutdown lock | Shutdown lock |
| `input_action_before_shutdown` (Action to enable shutdown) | Action before switching off: a `script`, `button` or `input_button` entity | Shutdown lock |
| `input_delay_before_off` | Delay from standby to off (s) | Shutdown lock |
| `input_switch_force_enabled` (Switch force enabled) | One-time lock switch, or the `advanced_device.lock_shutdown` action | Entities / Actions |
| `input_name_status` (Status attribute name) | not needed; the status is a sensor entity | |

Notes on the mapping:

- **Action before switching off.** The blueprint accepted an inline action. The integration accepts only an entity from the domains `script`, `button` or `input_button`. If your action is inline, create a script with those actions and select the script.
- **Icons.** The blueprint set icons for four states. The integration has an icon for each of the eight statuses. Icons not set in the blueprint take the profile's value.
- **Thresholds.** Values are not copied automatically. Enter them again in the Power thresholds step. Choose the profile that matches the appliance first, because its values prefill that step.
- **Shutdown lock.** The integration requires a standby threshold above 0 W when the shutdown lock is on.

## What is removed

These parts of the blueprint setup are no longer needed. Delete them after the integration works.

- **Template switch.** The integration's main switch replaces it. Remove the template switch and the automation that updated it.
- **The blueprint automation instance.** Delete it under **Settings → Automations & Scenes**.
- **The `python_script` helper** (`python_script.hass_entities`). The integration needs no `python_script` integration or script.
- **Status and icon attributes** on the template switch.

## Update automations and dashboards

The blueprint exposed the status as an attribute `status` on the template switch. The integration exposes it as the entity `sensor.<device name>_status`, with the states `off`, `starting`, `on`, `standby`, `idle`, `running`, `shutting_down` and `unavailable`.

Replace templates and conditions that read the attribute:

```yaml
# Before
condition: state
entity_id: switch.washer_template
attribute: status
state: running

# After
condition: state
entity_id: sensor.washer_status
state: running
```

Use the status sensor's entity ID in triggers, conditions and dashboard cards. The main switch of the device (`switch.<device name>`) replaces the template switch for turning the plug on and off.

For event-based automations, see the events and device triggers in the [reference](integration.md#events). The blueprint's "switch force enabled" logic is replaced by the one-time lock, which expires; see [One-time lock](integration.md#one-time-lock).

## Behaviour differences

- The blueprint's status for an unavailable plug was never set, because of a typo (`unavaiable`). The integration reports `unavailable` correctly.
- The idle status used the running duration. The integration has its own idle duration.
- **Maximum wait (new).** The blueprint has no maximum wait. In the integration, if the device does not reach standby within the maximum wait, the shutdown is cancelled and the plug stays on. The default is 0, which waits without limit.
- **Lock expiry (new).** A one-time lock expires after a set time, by default 60 minutes. Set the default to 0 for no expiry: the lock then ends only when a switch-off uses it up, or when it is turned off manually.
- **Re-enable after external off (new).** Optional, and limited to three attempts.
- **Missing power data.** The integration keeps the plug on when the power sensor is unavailable or data is missing. Auto-off does not fire, and a pending shutdown does not complete, until power data returns.
