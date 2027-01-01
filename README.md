# TP-Link Easy Smart (UDP) for Home Assistant

Control your TP-Link Easy Smart switches right from Home Assistant. Instead of logging into the switch's web page, this integration talks over the same UDP protocol as TP-Link's Easy Smart Configuration Utility.

## What you can do

Your switch shows up as a device in Home Assistant, with each port as its own device underneath it. Depending on what your switch reports, you can:

- Switch ports and PoE on or off, or power cycle a PoE port with one button.
- Adjust port speed, flow control, PoE priority, PoE power limits, extended range, and the total PoE budget.
- Set up PoE auto-recovery to ping a device and power cycle its port if it stops responding.
- Turn the LEDs on or off, reboot the switch, clear the packet counters, and run a cable test.
- Check link state and speed, packet counts, and PoE power, voltage, current, class, and status.

Hitting the power cycle button turns PoE off, waits 10 seconds, and turns it back on. You can adjust that wait time and how often Home Assistant polls the switch (every 30 seconds by default) on the switch's device page.

<!-- ha-marketplace:exclude-start -->
## How to install

You must have a GitHub account connected to Home Assistant's Marketplace before adding a repository like this one, and if you haven't already, it will prompt you to connect one when you add the repository.

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=chrisbennight&repository=ha-tp-easy-link-udp-rs&category=integration)

You can also add it yourself: go to **Settings > Marketplace**, select **Add from link**, and paste `https://github.com/chrisbennight/ha-tp-easy-link-udp-rs`. Once the download finishes, restart Home Assistant.

Next, go to **Settings > Devices & services**, select **Add integration**, and search for **TP-Link Easy Smart (UDP)**. Choose your switch from the list—or enter its IP and MAC address manually—then put in its username and password.

<!-- ha-marketplace:exclude-end -->

## Requirements

- Home Assistant 2026.12 or newer on a 64-bit Intel, AMD, or Arm machine.
- Home Assistant on the same network segment as the switch, or a UDP relay for ports 29808 and 29809 that keeps the original source addresses.
- Host networking or a network interface on that segment if Home Assistant runs in a container.

## A few notes

- Testing of this integration so far has only used simulated switches, not physical ones, and PoE control over UDP specifically hasn't been verified on a physical switch.
- Traffic is counted in packets—the switch does not report Mbps.

Under the hood, the protocol work is handled by [tplink-easy-smart-rs](https://github.com/chrisbennight/tplink-easy-smart-rs), which comes bundled with every release.
