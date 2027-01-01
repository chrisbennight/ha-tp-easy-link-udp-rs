"""Setup, reauthentication and reconfiguration."""

from unittest.mock import Mock, patch

import pytest

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .conftest import DATA, MAC, EasySmartError, LoginError, SwitchTimeoutError, library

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
    flow = await start(hass)
    data = LOGIN | {"address": "192.0.2.10", "mac": "02-00-00-00-00-02"}
    switch.check_login.side_effect = error
    result = await submit(hass, flow, data)
    assert result["errors"] == {"base": expected}
    assert result["description_placeholders"] == {"error": str(error)}
    switch.check_login.side_effect = None
    result = await submit(hass, flow, data)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == DATA | {"tables": TABLES}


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
    flow = await start(hass)
    data = LOGIN | {"address": "192.0.2.10", "mac": MAC}
    result = await submit(hass, flow, data)
    assert result["errors"] == {"base": "cannot_connect"}
    assert result["description_placeholders"] == {"error": "no answer"}


async def test_a_switch_is_added_once(hass: HomeAssistant, entry) -> None:
    """A second entry for a switch is refused."""
    flow = await start(hass)
    data = LOGIN | {"address": "192.0.2.11", "mac": MAC}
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
