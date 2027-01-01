# TP-Link Easy Smart (UDP) for Home Assistant

Bring your TP-Link Easy Smart switch into Home Assistant to keep an eye on port status, link speeds, and packet errors, or toggle ports and manage PoE right from your dashboards and automations. Everything stays on your local network. Because it speaks the same UDP protocol as TP-Link's Easy Smart Configuration Utility, it doesn't rely on the switch's web page.

<img src="docs/images/switch-page.png" alt="Device page for the switch in Home Assistant, showing the model, firmware, port list, PoE power in use, and settings like LEDs and total PoE budget. The MAC address is hidden." width="640">

## What you get

Your switch appears as a device, with each port nested underneath as a device of its own. The exact controls and readings you see depend on what your switch reports.

| | What you can see | What you can change |
| --- | --- | --- |
| **Every port** | Link up or down, link speed, good and bad packets sent and received, cable test result | Port on or off, speed, flow control, run a cable test |
| **PoE ports** | Power, voltage, current, class, status | PoE on or off, power cycle, priority, power limit, extended range, auto-recovery |
| **The switch** | PoE power in use and available | LEDs, total PoE budget, PoE auto-recovery, restart, reset the packet counters |

<p>
  <img src="docs/images/port-readings.png" alt="Readings for a single port, showing good and bad packets sent and received, the cable test result, and a connected link at 1,000 Mbit/s. It also lists PoE class, current, power, status, and voltage." width="320">
  <img src="docs/images/port-settings.png" alt="Configuration options for a port, including PoE auto-recovery, power limit, extended range, flow control, PoE priority, and speed." width="275">
</p>

Those port readings help you catch problems that are easy to miss:

- **Link speed** flags a gigabit run that has dropped down to 100 Mbit/s.
- **Bad packets** creeping up over time often point to a failing cable.
- **Link** lets you see when a connected device drops off.

With PoE auto-recovery enabled, the switch handles the pinging itself and power cycles a port if the device stops answering. Home Assistant polls the switch every 30 seconds by default, and you can adjust that interval on the switch's device page.

## Automation examples

Replace the placeholder entity IDs below with your own. To add one, create a new automation, open the menu, choose **Edit in YAML**, and paste the code in.

### Spot a slow link

Sends a message when a gigabit device has been running at a lower speed for a minute.

```yaml
alias: Tell me when the NAS link slows down
triggers:
  - trigger: numeric_state
    entity_id: sensor.garage_switch_port_2_link_speed
    below: 1000
    for: "00:01:00"
actions:
  - action: notify.send_message
    target:
      entity_id: notify.my_phone
    data:
      message: >
        The NAS is connected at only
        {{ states('sensor.garage_switch_port_2_link_speed') }} Mbit/s.
```

### Know when a device drops off

```yaml
alias: Tell me when the printer drops off the network
triggers:
  - trigger: state
    entity_id: binary_sensor.garage_switch_port_5_link
    to: "off"
    for: "00:05:00"
actions:
  - action: notify.send_message
    target:
      entity_id: notify.my_phone
    data:
      message: The printer's network port has had no link for five minutes.
```

### Restart a camera that has gone offline

After a camera has been unavailable for five minutes, this presses the port's **Power cycle PoE** button. That cuts PoE power, waits 10 seconds, and turns it back on. You can adjust the wait time on the switch's device page.

<img src="docs/images/port-controls.png" alt="Controls for a single port, including a port switch, a PoE switch, and a button to power cycle PoE." width="360">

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

<!-- ha-marketplace:exclude-start -->
## Install

[![Button to open this repository in your Home Assistant Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=chrisbennight&repository=ha-tp-easy-link-udp-rs&category=integration)

Use the button above, or open **Settings > Marketplace**, choose **Add from link**, paste `https://github.com/chrisbennight/ha-tp-easy-link-udp-rs`, and select **Install**.

Adding a repository like this through the Marketplace requires a GitHub account. If you haven't linked one yet, it prompts you first.

You don't need to restart Home Assistant after the first install, though updates do require one.
<!-- ha-marketplace:exclude-end -->

## Set up

Setup opens on its own right after the install. You can also start it from **Settings > Devices & services > Add integration** by searching for **TP-Link Easy Smart (UDP)**.

Home Assistant scans your network for switches. Pick yours and sign in with the same username and password you use for the switch's web page.

**Switch not found?** Try **Search again**, or pick **Enter an address** to type in the switch's IP address and login. Home Assistant looks up the MAC address on its own and only asks for it if the switch doesn't report one. If that still fails, check the network and container requirements below.

## Requirements

- Home Assistant 2026.12 or newer on a 64-bit Intel, AMD, or Arm machine.
- Home Assistant and the switch on the same network segment. A UDP relay for ports 29808 and 29809 that preserves original source addresses might work, though it hasn't been tested.
- When running Home Assistant in a container, host networking or a network interface on that segment.

## Changes, removal and help

All of these live in the three-dot menu next to your switch under **Settings > Devices & services > TP-Link Easy Smart (UDP)**.

- **New IP address or login:** Select **Reconfigure**.
- **Remove it:** Select **Delete**. If you want the files gone as well, uninstall the integration from the Marketplace and restart Home Assistant.
- **Report a problem:** Select **Download diagnostics**, then [open an issue](https://github.com/chrisbennight/ha-tp-easy-link-udp-rs/issues) with the file and your switch's model, hardware version, and firmware. The file strips out your username, password, and MAC address, but it does include the switch's IP address and any addresses you've set for auto-recovery to ping.

## Good to know

- **Tested hardware:** Connecting and reading data work on a physical TL-SG1428PE (hardware 3.0, firmware 1.0.0 Build 20221012 Rel.50168), though PoE control is still unconfirmed on a physical switch and other models have only been simulated or remain untested.
- **Traffic:** The switch tracks packet counts rather than bandwidth, so there's no Mbps traffic reading.

Protocol handling comes from [tplink-easy-smart-rs](https://github.com/chrisbennight/tplink-easy-smart-rs), which ships with every release.
