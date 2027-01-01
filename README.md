# TP-Link Easy Smart (UDP) for Home Assistant

Monitor and control your TP-Link Easy Smart switch right from Home Assistant. You can check how much PoE power each port is delivering, power cycle a frozen camera with one button, or turn ports on and off from a dashboard or automation. Everything stays on your local network. It uses the same UDP protocol as TP-Link's Easy Smart Configuration Utility, so it doesn't need the switch's web page.

<img src="docs/images/switch-page.png" alt="The Home Assistant device page for a switch, showing its model, firmware, port list, PoE power in use, and settings like LEDs and total PoE budget. The MAC address is covered." width="640">

## What you get

Your switch shows up as a device, with each port listed as its own device underneath. What shows up depends on what your switch reports.

- **PoE:** Turn PoE on or off for a port, or power cycle it with one button. Check each port's power, voltage, current, class, and status, along with how much of the switch's total PoE budget is in use. You can also adjust each port's priority and power limit, toggle extended range, and set the total budget.
- **PoE auto-recovery:** Let the switch itself ping a device and power cycle its port if it stops responding.
- **Ports:** Turn ports on or off, set speed and flow control, check link state and speed, track good and bad packet counts, and run a cable test.
- **The switch:** Turn the LEDs on or off, restart the switch, and reset the packet counters.

<p>
  <img src="docs/images/port-controls.png" alt="Controls for a single port, with switches for the port and PoE plus a button to power cycle PoE." width="49%">
  <img src="docs/images/port-poe-readings.png" alt="Readings for a port showing a 1,000 Mbit/s link speed and PoE class 4. It is delivering power at 54 V, 100 mA, and 5 W." width="49%">
</p>

Pressing the power cycle button cuts PoE, waits 10 seconds, and turns it back on. You can adjust that wait on the switch's device page, along with how often Home Assistant reads the switch (every 30 seconds by default).

<details>
<summary>Every setting for a port</summary>

<img src="docs/images/port-settings.png" alt="Configuration options for a port, covering PoE auto-recovery, power limit, extended range, flow control, PoE priority, and speed." width="360">

</details>

## Automation examples

Swap out the placeholder entity IDs below for your own. To use an example, create a new automation, pick **Edit in YAML** from the menu, and paste it in.

### Restart a camera that has gone offline

When a camera has been unavailable for five minutes, this briefly cuts its power so it starts back up.

```yaml
alias: Power cycle the driveway camera when it goes offline
triggers:
  - trigger: state
    entity_id: camera.driveway
    to: unavailable
    for: "00:05:00"
actions:
  - action: button.press
    target:
      entity_id: button.garage_switch_port_4_power_cycle_poe
```

### Turn off an access point overnight

```yaml
alias: Turn off the guest access point overnight
triggers:
  - trigger: time
    at: "23:00:00"
    id: night
  - trigger: time
    at: "06:30:00"
actions:
  - if:
      - condition: trigger
        id: night
    then:
      - action: switch.turn_off
        target:
          entity_id: switch.garage_switch_port_7_poe
    else:
      - action: switch.turn_on
        target:
          entity_id: switch.garage_switch_port_7_poe
```

### Get a message when PoE power use is high

This assumes a 250 W PoE budget, so adjust the number to match your switch.

```yaml
alias: Tell me when the switch is running low on PoE power
triggers:
  - trigger: numeric_state
    entity_id: sensor.garage_switch_poe_power_in_use
    above: 200
    for: "00:05:00"
actions:
  - action: notify.send_message
    target:
      entity_id: notify.my_phone
    data:
      message: >
        The garage switch is using
        {{ states('sensor.garage_switch_poe_power_in_use') }} W of PoE power.
```

<!-- ha-marketplace:exclude-start -->
## Install

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=chrisbennight&repository=ha-tp-easy-link-udp-rs&category=integration)

Use the button above, or head to **Settings > Marketplace**, pick **Add from link**, paste `https://github.com/chrisbennight/ha-tp-easy-link-udp-rs`, and select **Install**.

Adding a repository like this through the Marketplace requires a GitHub account. If you haven't connected one yet, it asks you to do that first.

You don't need to restart after the first install, though later updates do require one.
<!-- ha-marketplace:exclude-end -->

## Set up

Setup opens right after the install. You can also start it anytime from **Settings > Devices & services > Add integration** by searching for **TP-Link Easy Smart (UDP)**.

Home Assistant scans your network for switches. Pick yours and enter the username and password for the switch's web page. If nothing turns up, you can scan again or enter the details manually with the switch's IP address and login. Home Assistant looks up the MAC address on its own and only asks for it if the switch doesn't answer.

## Requirements

- Home Assistant 2026.12 or newer on a 64-bit Intel, AMD, or Arm machine.
- Home Assistant and the switch on the same network segment. A UDP relay for ports 29808 and 29809 that preserves the original source addresses might work too, though this hasn't been tested.
- If you run Home Assistant in a container, either host networking or a network interface on that same segment.

## Good to know

- **Tested hardware:** On physical hardware, the integration has only been connected to and read from a TL-SG1428PE (hardware 3.0, firmware 1.0.0 Build 20221012 Rel.50168). PoE control isn't confirmed on a physical switch yet, and other models have either only been simulated or not tried at all.
- **Traffic:** The switch counts packets, so there's no Mbps traffic reading.

If something doesn't work with your model, [open an issue](https://github.com/chrisbennight/ha-tp-easy-link-udp-rs/issues) and include the model, hardware version, and firmware.

The protocol itself is handled by [tplink-easy-smart-rs](https://github.com/chrisbennight/tplink-easy-smart-rs), which is included in every release.
