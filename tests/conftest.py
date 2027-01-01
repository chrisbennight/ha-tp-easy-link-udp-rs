"""A stand-in for the bundled library, which only loads on Linux."""

import asyncio
from ipaddress import IPv4Interface
import sys
from types import ModuleType
from types import SimpleNamespace as Row
from unittest.mock import Mock, patch

import pytest
from pytest_homeassistant.common import MockConfigEntry

from homeassistant.core import HomeAssistant

MAC = "02:00:00:00:00:02"
DATA = {
    "address": "192.0.2.10",
    "mac": MAC,
    "username": "admin",
    "password": "secret",
    "session": "static",
    "offer": None,
}


class EasySmartError(Exception):
    """Base class of the library's errors."""


class SwitchTimeoutError(EasySmartError):
    """No answer."""


class LoginError(EasySmartError):
    """Login refused."""


class UnconfirmedError(EasySmartError):
    """Sent, outcome not known."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


library = ModuleType("custom_components.tplink_easy_smart_udp.library")
library.EasySmartError = EasySmartError
library.SwitchTimeoutError = SwitchTimeoutError
library.LoginError = LoginError
library.UnconfirmedError = UnconfirmedError
library.CableResult = library.Snapshot = library.SwitchInfo = Row
library.Switch = Mock()
library.discover = Mock()
sys.modules[library.__name__] = library

from custom_components.tplink_easy_smart_udp import connection  # noqa: E402


def answer_at(*addresses: str):
    """Return a search in which a switch only answers requests to these."""

    def discover(interface, interface_mac, key, target, *, window):
        return [Row(mac=MAC, address="192.0.2.10")] if target in addresses else []

    return discover


def make_snapshot(poe: bool = True) -> Row:
    """Return a switch with two ports, the first with PoE if asked for."""
    snapshot = Row(
        info=Row(
            mac=MAC,
            address="192.0.2.10",
            model="TL-SG108PE",
            name="Desk",
            hardware="5.0",
            firmware="1.0.0",
        ),
        ports=[
            Row(
                port=port,
                enabled=True,
                speed="auto",
                flow_control=False,
                link="1000-full",
                link_mbps=1000,
                flow_control_active=False,
            )
            for port in (1, 2)
        ],
        counters=[Row(port=1, tx_good=1, tx_bad=0, rx_good=2, rx_bad=0)],
        poe_budget=None,
        poe_ports=None,
        poe_recovery_enabled=None,
        poe_recovery_ports=None,
        poe_extended=None,
        led=True,
    )
    if poe:
        snapshot.poe_budget = Row(
            limit_w=64.0, minimum_w=1.0, maximum_w=64.0, used_w=4.0, remaining_w=60.0
        )
        snapshot.poe_ports = [
            Row(
                port=1,
                enabled=True,
                priority="low",
                limit_w="auto",
                status="supplying",
                power_w=4.0,
                current_ma=75,
                voltage_v=53.0,
                device_class=3,
            )
        ]
        snapshot.poe_recovery_enabled = True
        snapshot.poe_recovery_ports = [
            Row(
                port=1,
                enabled=False,
                target=None,
                startup_s=60,
                interval_s=30,
                failure_threshold=5,
                break_s=10,
            )
        ]
        snapshot.poe_extended = {1: False}
    return snapshot


@pytest.fixture(autouse=True)
def _setup(enable_custom_integrations):
    """Load this integration, on a host with one network adapter."""
    adapter = connection.Interface(
        IPv4Interface("192.0.2.1/24"), "02:00:00:00:00:01", True, True
    )

    async def interfaces(hass: HomeAssistant) -> list[connection.Interface]:
        # The real lookup always gives way to the event loop, and the progress
        # step of the config flow relies on that.
        await asyncio.sleep(0)
        return [adapter]

    with patch.object(connection, "async_get_interfaces", interfaces):
        yield


@pytest.fixture
def switch() -> Mock:
    """Return the one switch on the network."""
    library.Switch.reset_mock(side_effect=True)
    library.discover.reset_mock(side_effect=True)
    library.discover.return_value = []
    switch = library.Switch.return_value = Mock()
    switch.read.return_value = make_snapshot()
    return switch


@pytest.fixture
async def entry(hass: HomeAssistant, switch: Mock) -> MockConfigEntry:
    """Return the switch, set up."""
    return await add_entry(hass)


async def add_entry(hass: HomeAssistant) -> MockConfigEntry:
    """Set up the switch."""
    entry = MockConfigEntry(
        domain="tplink_easy_smart_udp", title="Desk", unique_id=MAC, data=DATA
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
