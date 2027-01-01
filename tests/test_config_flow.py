"""Setup, reauthentication and reconfiguration."""

from unittest.mock import Mock, patch

import pytest

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .conftest import (
    DATA,
    MAC,
    EasySmartError,
    LoginError,
    Row,
    SwitchTimeoutError,
    answer_at,
    library,
)

DOMAIN = "tplink_easy_smart_udp"
TABLES = [
    "counters",
    "led",
    "poe_budget",
    "poe_extended",
    "poe_ports",
    "poe_recovery_ports",
]
LOGIN = {"username": "admin", "password": "secret"}


@pytest.fixture(autouse=True)
def _no_setup():
    with patch(f"custom_components.{DOMAIN}.async_setup_entry"):
        yield


async def submit(hass: HomeAssistant, flow: dict, data: dict) -> dict:
    """Fill in a form and wait for the login attempts behind it."""
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], data)
    if result["type"] is FlowResultType.SHOW_PROGRESS:
        await hass.async_block_till_done()
        result = await hass.config_entries.flow.async_configure(flow["flow_id"])
    return result


async def start(hass: HomeAssistant) -> dict:
    """Start adding a switch."""
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )


async def choose(hass: HomeAssistant, flow: dict, step: str) -> dict:
    """Pick one of the options after a search without results."""
    return await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"next_step_id": step}
    )


async def start_manual(hass: HomeAssistant) -> dict:
    """Get to the form that asks for an address."""
    return await choose(hass, await start(hass), "manual")


async def test_discovered_switch_finds_its_login_method(
    hass: HomeAssistant, switch: Mock
) -> None:
    """Setup goes on after a refusal and stores the method that works."""
    library.discover.return_value = [switch.read.return_value.info]
    switch.check_login.side_effect = [LoginError("no"), SwitchTimeoutError(), None]
    flow = await start(hass)
    flow = await submit(hass, flow, {"switch": f"192.0.2.10 {MAC}"})
    assert list(flow["data_schema"].schema) == ["username", "password"]
    result = await submit(hass, flow, LOGIN)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Desk"
    assert result["data"] == DATA | {
        "session": "token",
        "offer": "fixed-short",
        "tables": TABLES,
    }


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (LoginError("no"), "invalid_auth"),
        (EasySmartError("no reply"), "cannot_connect"),
        (ValueError("bad address"), "cannot_connect"),
    ],
)
async def test_manual_switch_after_an_error(
    hass: HomeAssistant, switch: Mock, error: Exception, expected: str
) -> None:
    """The form comes back with the error and can be sent again."""
    library.discover.side_effect = answer_at("192.0.2.10")
    flow = await start_manual(hass)
    data = LOGIN | {"address": "192.0.2.10"}
    switch.check_login.side_effect = error
    result = await submit(hass, flow, data)
    assert result["errors"] == {"base": expected}
    assert result["description_placeholders"] == {"error": str(error)}
    switch.check_login.side_effect = None
    result = await submit(hass, flow, data)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == DATA | {"tables": TABLES}


async def test_an_empty_search_can_be_repeated(
    hass: HomeAssistant, switch: Mock
) -> None:
    """The choice comes back until a switch answers."""
    flow = await start(hass)
    assert flow["type"] is FlowResultType.MENU
    assert flow["step_id"] == "not_found"
    flow = await choose(hass, flow, "user")
    assert flow["type"] is FlowResultType.MENU
    library.discover.return_value = [switch.read.return_value.info]
    flow = await choose(hass, flow, "user")
    assert flow["step_id"] == "user"
    flow = await submit(hass, flow, {"switch": f"192.0.2.10 {MAC}"})
    result = await submit(hass, flow, LOGIN)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_an_address_can_be_entered_when_others_were_found(
    hass: HomeAssistant, switch: Mock
) -> None:
    """The list of switches leads to the same form."""
    library.discover.return_value = [switch.read.return_value.info]
    flow = await submit(hass, await start(hass), {"switch": "manual"})
    assert list(flow["data_schema"].schema) == ["address", "username", "password"]


@pytest.mark.parametrize("other", ["192.0.2.11", None])
async def test_the_mac_address_is_asked_for_when_the_switch_does_not_tell(
    hass: HomeAssistant, switch: Mock, other: str | None
) -> None:
    """Everything typed before is kept, and replies from others do not count."""
    flow = await start_manual(hass)
    if other:
        library.discover.return_value = [Row(mac="02:00:00:00:00:04", address=other)]
    else:
        library.discover.side_effect = EasySmartError("busy")
    flow = await submit(hass, flow, LOGIN | {"address": "192.0.2.10"})
    assert flow["step_id"] == "mac"
    assert list(flow["data_schema"].schema) == ["mac"]
    result = await submit(hass, flow, {"mac": "02-00-00-00-00-02"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == DATA | {"tables": TABLES}


async def test_an_address_that_is_not_one(hass: HomeAssistant, switch: Mock) -> None:
    """The form comes back without asking for a MAC address."""
    flow = await start_manual(hass)
    result = await submit(hass, flow, LOGIN | {"address": "192.0.2"})
    assert result["step_id"] == "connect"
    assert result["errors"] == {"base": "cannot_connect"}


async def test_a_failed_read_is_not_a_wrong_password(
    hass: HomeAssistant, switch: Mock
) -> None:
    """The error is the one from the login method the switch accepted."""
    switch.check_login.side_effect = [
        LoginError("no"),
        None,
        LoginError("no"),
        SwitchTimeoutError(),
    ]
    switch.read.side_effect = SwitchTimeoutError("no answer")
    library.discover.side_effect = answer_at("192.0.2.10")
    flow = await start_manual(hass)
    data = LOGIN | {"address": "192.0.2.10"}
    result = await submit(hass, flow, data)
    assert result["errors"] == {"base": "cannot_connect"}
    assert result["description_placeholders"] == {"error": "no answer"}


async def test_a_switch_is_added_once(hass: HomeAssistant, entry) -> None:
    """A second entry for a switch is refused."""
    flow = await start_manual(hass)
    library.discover.return_value = [Row(mac=MAC, address="192.0.2.11")]
    data = LOGIN | {"address": "192.0.2.11"}
    result = await submit(hass, flow, data)
    assert result["reason"] == "already_configured"


async def test_reauth_looks_for_the_login_method_again(
    hass: HomeAssistant, switch: Mock, entry
) -> None:
    """A firmware update can change the login method."""
    flow = await entry.start_reauth_flow(hass)
    switch.check_login.side_effect = [LoginError("no"), None]
    result = await submit(hass, flow, LOGIN | {"password": "new"})
    assert result["reason"] == "reauth_successful"
    assert entry.data["password"] == "new"
    assert entry.data["session"] == "tokenless"


async def test_reconfigure_changes_the_address(
    hass: HomeAssistant, switch: Mock, entry
) -> None:
    """The address can be changed by hand."""
    flow = await entry.start_reconfigure_flow(hass)
    result = await submit(hass, flow, LOGIN | {"address": "192.0.2.20"})
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["address"] == "192.0.2.20"
