"""Open switches and find them on the network."""

from functools import partial
from ipaddress import IPv4Interface, ip_address
from pathlib import Path
from typing import Any, NamedTuple

from homeassistant.components import network
from homeassistant.const import CONF_ADDRESS, CONF_MAC, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from .const import CONF_OFFER, CONF_SESSION, PROTOCOL_KEY
from .library import EasySmartError, Switch, SwitchInfo, discover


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
                path.read_text().strip(),
                adapter["enabled"],
            )
            for adapter in adapters
            if (path := Path(f"/sys/class/net/{adapter['name']}/address")).exists()
            for ip in adapter["ipv4"]
            if not ip_address(ip["address"]).is_loopback
        ]

    return await hass.async_add_executor_job(read)


async def async_open_switch(hass: HomeAssistant, data: dict[str, Any]) -> Switch:
    """Prepare a switch on the adapter that shares its network."""
    interfaces = await async_get_interfaces(hass)
    if not interfaces:
        raise EasySmartError("Home Assistant has no IPv4 network adapter")
    address = ip_address(data[CONF_ADDRESS])
    interface = next((i for i in interfaces if address in i.ip.network), interfaces[0])
    return Switch(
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


async def async_discover(
    hass: HomeAssistant, near: str | None = None
) -> list[SwitchInfo]:
    """Find switches on the enabled adapters, or on the network of one address."""
    found = []
    for interface in await async_get_interfaces(hass):
        ip = interface.ip
        if ip_address(near) in ip.network if near else interface.enabled:
            found += await hass.async_add_executor_job(
                partial(
                    discover,
                    str(ip.ip),
                    interface.mac,
                    PROTOCOL_KEY,
                    str(ip.network.broadcast_address),
                )
            )
    return found
