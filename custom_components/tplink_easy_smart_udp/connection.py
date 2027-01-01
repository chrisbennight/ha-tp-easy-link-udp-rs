"""Open switches and find them on the network."""

from collections.abc import Mapping
from functools import partial
from ipaddress import IPv4Interface, ip_address
import logging
from pathlib import Path
import re
from typing import Any, NamedTuple

from homeassistant.components import network
from homeassistant.const import CONF_ADDRESS, CONF_MAC, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from .const import CONF_OFFER, CONF_SESSION, CONF_TABLES, PROTOCOL_KEY
from .library import EasySmartError, LoginError, Snapshot, Switch, SwitchInfo, discover

_LOGGER = logging.getLogger(__name__)

# Firmware does not say which login it expects, so setup tries these in turn.
LOGIN_METHODS = (
    ("static", None),
    ("tokenless", "fixed-short"),
    ("token", "fixed-short"),
    ("token", "fixed-long"),
)

MAC_ADDRESS = re.compile("[0-9a-f]{2}(:[0-9a-f]{2}){5}")

OPTIONAL_TABLES = (
    "counters",
    "led",
    "poe_budget",
    "poe_extended",
    "poe_ports",
    "poe_recovery_ports",
)


class Interface(NamedTuple):
    """One IPv4 address of this host."""

    ip: IPv4Interface
    mac: str
    enabled: bool


async def async_get_interfaces(hass: HomeAssistant) -> list[Interface]:
    """List this host's IPv4 addresses, the default adapter first."""
    adapters = sorted(
        await network.async_get_adapters(hass), key=lambda row: not row["default"]
    )

    def read() -> list[Interface]:
        return [
            Interface(
                IPv4Interface(f"{ip['address']}/{ip['network_prefix']}"),
                mac,
                adapter["enabled"],
            )
            for adapter in adapters
            if (path := Path(f"/sys/class/net/{adapter['name']}/address")).exists()
            # Tunnels have an empty address, or one of another length.
            and MAC_ADDRESS.fullmatch(mac := path.read_text().strip())
            for ip in adapter["ipv4"]
            if not ip_address(ip["address"]).is_loopback
        ]

    return await hass.async_add_executor_job(read)


async def async_open_switch(hass: HomeAssistant, data: Mapping[str, Any]) -> Switch:
    """Prepare a switch on the adapter that shares its network."""
    interfaces = await async_get_interfaces(hass)
    if not interfaces:
        raise EasySmartError("Home Assistant has no IPv4 network adapter")
    address = ip_address(data[CONF_ADDRESS])
    interface = next((i for i in interfaces if address in i.ip.network), interfaces[0])
    return await hass.async_add_executor_job(
        partial(
            Switch,
            data[CONF_ADDRESS],
            data[CONF_MAC],
            interface=str(interface.ip.ip),
            interface_mac=interface.mac,
            static_key=PROTOCOL_KEY,
            username=data[CONF_USERNAME],
            password=data[CONF_PASSWORD],
            session=data[CONF_SESSION],
            offer=data[CONF_OFFER],
        )
    )


def known_tables(data: Mapping[str, Any], snapshot: Snapshot) -> list[str]:
    """List the tables the switch has reported, now or before."""
    found = {t for t in OPTIONAL_TABLES if getattr(snapshot, t) is not None}
    return sorted(found.union(data.get(CONF_TABLES, ())))


async def async_discover(
    hass: HomeAssistant, near: str | None = None
) -> list[SwitchInfo]:
    """Find switches on the enabled adapters, and on the network of one address."""
    found = []
    for interface in await async_get_interfaces(hass):
        ip = interface.ip
        if interface.enabled or (near and ip_address(near) in ip.network):
            try:
                found += await hass.async_add_executor_job(
                    partial(
                        discover,
                        str(ip.ip),
                        interface.mac,
                        PROTOCOL_KEY,
                        str(ip.network.broadcast_address),
                    )
                )
            except EasySmartError as err:
                # The other adapters can still find the switch.
                _LOGGER.warning("Could not search from %s: %s", ip.ip, err)
    return found


async def async_log_in(
    hass: HomeAssistant, data: Mapping[str, Any]
) -> tuple[dict[str, Any], Snapshot]:
    """Find the login method that works and return it with a first read."""
    failure: EasySmartError | None = None
    said_most = -1
    for session, offer in LOGIN_METHODS:
        candidate = {**data, CONF_SESSION: session, CONF_OFFER: offer}
        accepted = False
        try:
            switch = await async_open_switch(hass, candidate)
            await hass.async_add_executor_job(switch.check_login)
            accepted = True
            snapshot = await hass.async_add_executor_job(switch.read)
        except EasySmartError as err:
            # A failure after the login worked says more than a refusal, and a
            # refusal says more than silence.
            says = 2 if accepted else int(isinstance(err, LoginError))
            if says > said_most:
                failure, said_most = err, says
        else:
            return candidate | {CONF_TABLES: known_tables(data, snapshot)}, snapshot
    raise failure
