"""Polling, entities, changes and the power cycle."""

import asyncio
from datetime import timedelta
from ipaddress import IPv4Interface
from pathlib import Path
from unittest.mock import AsyncMock, Mock, call, patch

import pytest
from pytest_homeassistant.common import async_fire_time_changed
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry

from custom_components.tplink_easy_smart_udp import connection, coordinator
from custom_components.tplink_easy_smart_udp.connection import async_get_interfaces
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from .conftest import (
    MAC,
    EasySmartError,
    LoginError,
    Row,
    SwitchTimeoutError,
    UnconfirmedError,
    add_entry,
    answer_at,
    library,
    make_snapshot,
)

OFF = call.set_poe_port(1, enabled=False)
ON = call.set_poe_port(1, enabled=True)


def entity_id(hass: HomeAssistant, domain: str, key: str) -> str:
    """Find an entity by the end of its unique ID."""
    found = er.async_get(hass).async_get_entity_id(
        domain, "tplink_easy_smart_udp", f"{MAC}_{key}"
    )
    assert found, key
    return found


def state(hass: HomeAssistant, domain: str, key: str) -> str:
    """Return the state of an entity."""
    return hass.states.get(entity_id(hass, domain, key)).state


async def act(hass: HomeAssistant, domain: str, key: str, service: str, **data) -> None:
    """Use an entity."""
    target = {"entity_id": entity_id(hass, domain, key)}
    await hass.services.async_call(domain, service, data, target=target, blocking=True)


async def poll(hass: HomeAssistant) -> None:
    """Let the next poll happen."""
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=40))
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_a_silent_table_after_a_timeout_is_looked_for_again(
    hass: HomeAssistant, switch: Mock, entry
) -> None:
    """A lost first read does not skip the check for missing tables."""
    partial = make_snapshot(poe=False)
    switch.read.side_effect = [SwitchTimeoutError(), partial, make_snapshot()]
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass, "switch", "1_poe") == "on"


async def test_one_failing_adapter_does_not_stop_the_search(
    hass: HomeAssistant, switch: Mock, caplog: pytest.LogCaptureFixture
) -> None:
    """Switches on the other adapters are still found."""
    adapter = (await connection.async_get_interfaces(hass))[0]
    other = connection.Interface(
        IPv4Interface("198.51.100.1/24"), "02:00:00:00:00:03", True, False
    )
    info = Row(mac=MAC, address="198.51.100.10")

    def discover(*args, **kwargs):
        if args[3] == "192.0.2.255":
            raise EasySmartError("busy")
        return [info] if args[3] == "198.51.100.255" else []

    library.discover.side_effect = discover

    async def interfaces(hass: HomeAssistant) -> list[connection.Interface]:
        return [adapter, other]

    with patch.object(connection, "async_get_interfaces", interfaces):
        assert await connection.async_discover(hass) == [info]
    assert caplog.text.count("Could not search 192.0.2.255 from 192.0.2.1: busy") == 1
    # The system sends this broadcast from the default adapter only.
    assert {(c.args[0], c.args[3]) for c in library.discover.call_args_list} == {
        ("192.0.2.1", "192.0.2.255"),
        ("192.0.2.1", "255.255.255.255"),
        ("198.51.100.1", "198.51.100.255"),
    }


@pytest.mark.parametrize("target", ["192.0.2.255", "255.255.255.255"])
async def test_either_broadcast_finds_a_switch(
    hass: HomeAssistant, switch: Mock, target: str
) -> None:
    """A switch that answers one of them every time is listed once."""
    library.discover.side_effect = answer_at(target)
    assert [i.address for i in await connection.async_discover(hass)] == ["192.0.2.10"]


async def test_a_lost_search_request_is_repeated(
    hass: HomeAssistant, switch: Mock
) -> None:
    """A switch is found when only the last request reaches it."""
    info = Row(mac=MAC, address="192.0.2.10")
    library.discover.side_effect = [[], EasySmartError("busy"), [], [], [], [info]]
    assert await connection.async_discover(hass) == [info]


async def test_copies_of_a_reply_are_merged(hass: HomeAssistant, switch: Mock) -> None:
    """Two switches that answer every request are two results."""
    library.discover.return_value = [
        Row(mac=MAC, address="192.0.2.10"),
        Row(mac=MAC.replace(":", "-"), address="192.0.2.10"),
        Row(mac="02:00:00:00:00:04", address="192.0.2.11"),
    ]
    found = await connection.async_discover(hass)
    assert [info.address for info in found] == ["192.0.2.10", "192.0.2.11"]


@pytest.mark.parametrize("poe", [True, False])
async def test_entities_follow_the_reported_tables(
    hass: HomeAssistant, switch: Mock, poe: bool
) -> None:
    """Every entity is enabled, and only reported features have one."""
    switch.read.return_value = make_snapshot(poe)
    entry = await add_entry(hass)
    assert entry.state is ConfigEntryState.LOADED
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert not [e.entity_id for e in entities if e.disabled_by or e.hidden_by]
    for key in ("poe", "recovery", "power_cycle", "extended"):
        assert any(key in e.unique_id for e in entities) is poe
    registry = dr.async_get(hass)
    (device,) = dr.async_entries_for_config_entry(registry, entry.entry_id)
    ports = dr.async_child_entries_for_config_entry(registry, entry.entry_id)
    assert device.name == "Desk"
    assert sorted(port.name for port in ports) == ["Port 1", "Port 2"]
    assert hass.states.get("switch.desk_port_1").name == "Port 1"
    assert state(hass, "binary_sensor", "1_link") == "on"
    assert state(hass, "sensor", "1_packets_rx_good") == "2"
    if poe:
        assert state(hass, "number", "1_poe_limit") == "unknown"
        assert state(hass, "switch", "1_automatic_power_limit") == "on"
        budget = hass.states.get(entity_id(hass, "number", "poe_budget"))
        assert (budget.attributes["min"], budget.attributes["max"]) == (1.0, 64.0)


@pytest.mark.parametrize(
    ("domain", "key", "service", "data", "expected"),
    [
        ("switch", "1_port", "turn_off", {}, call.set_port(1, enabled=False)),
        ("switch", "1_poe", "turn_off", {}, OFF),
        ("switch", "led", "turn_off", {}, call.set_led(enabled=False)),
        ("switch", "recovery", "turn_on", {}, call.set_poe_recovery(enabled=True)),
        (
            "switch",
            "1_extended_range",
            "turn_on",
            {},
            call.set_poe_extended(1, enabled=True),
        ),
        (
            "number",
            "1_poe_limit",
            "set_value",
            {"value": 7.5},
            call.set_poe_port(1, limit_w=7.5),
        ),
        (
            "number",
            "poe_budget",
            "set_value",
            {"value": 40},
            call.set_poe_budget(limit_w=40.0),
        ),
        (
            "number",
            "1_recovery_break",
            "set_value",
            {"value": 20},
            call.set_poe_recovery_port(1, break_s=20),
        ),
        (
            "select",
            "1_speed",
            "select_option",
            {"option": "100-full"},
            call.set_port(1, speed="100-full"),
        ),
        (
            "text",
            "1_recovery_target",
            "set_value",
            {"value": ""},
            call.set_poe_recovery_port(1, target="0.0.0.0"),
        ),
        ("button", "restart", "press", {}, call.restart(save=True)),
        ("button", "clear_counters", "press", {}, call.clear_counters()),
    ],
)
async def test_a_change_is_sent_once_and_read_back(
    hass: HomeAssistant, switch: Mock, entry, domain, key, service, data, expected
) -> None:
    """Each control calls its library method, and a read follows."""
    switch.reset_mock()
    await act(hass, domain, key, service, **data)
    assert switch.mock_calls == [expected, call.read()]


async def test_turning_off_automatic_keeps_a_limit_set_just_before(
    hass: HomeAssistant, switch: Mock, entry
) -> None:
    """The port is read first, as the last poll can be out of date."""
    assert state(hass, "switch", "1_automatic_power_limit") == "on"
    switch.read.return_value = make_snapshot()
    switch.read.return_value.poe_ports[0].limit_w = 7.5
    await act(hass, "switch", "1_automatic_power_limit", "turn_off")
    switch.set_poe_port.assert_not_called()
    assert state(hass, "number", "1_poe_limit") == "7.5"


@pytest.mark.parametrize("found", [7.5, "auto", None])
async def test_turning_off_automatic_reads_an_unknown_limit_first(
    hass: HomeAssistant, switch: Mock, entry, found
) -> None:
    """A lower limit is not replaced because its table was silent for a while."""
    switch.read.side_effect = SwitchTimeoutError()
    await poll(hass)
    switch.read.side_effect = None
    switch.read.return_value = make_snapshot(poe=False)
    await poll(hass)
    assert state(hass, "switch", "1_automatic_power_limit") == "unknown"
    if found is None:
        with pytest.raises(HomeAssistantError) as raised:
            await act(hass, "switch", "1_automatic_power_limit", "turn_off")
        assert raised.value.translation_key == "not_sent"
    else:
        switch.read.return_value = make_snapshot()
        switch.read.return_value.poe_ports[0].limit_w = found
        await act(hass, "switch", "1_automatic_power_limit", "turn_off")
    sent = [call(1, limit_w=30.0)] if found == "auto" else []
    assert switch.set_poe_port.mock_calls == sent


async def test_cable_test(hass: HomeAssistant, switch: Mock, entry) -> None:
    """The result of a cable test shows on the port."""
    switch.cable_test.return_value = Row(port=2, condition="open", distance=12)
    await act(hass, "button", "2_cable_test", "press")
    result = hass.states.get(entity_id(hass, "sensor", "2_cable_result"))
    assert (result.state, result.attributes["distance"]) == ("open", 12)


async def test_readings_show_the_decimals_the_switch_reports(
    hass: HomeAssistant, switch: Mock, entry
) -> None:
    """An install from before gets them too, but a user's own choice stays."""
    registry = er.async_get(hass)
    decimals = {
        "1_link_speed": 0,
        "1_poe_power": 1,
        "1_poe_voltage": 1,
        "1_poe_current": 0,
        "poe_used": 1,
        "poe_remaining": 1,
    }
    ids = {key: entity_id(hass, "sensor", key) for key in decimals}

    def shown() -> dict[str, int]:
        return {
            key: registry.async_get(name).options["sensor"][
                "suggested_display_precision"
            ]
            for key, name in ids.items()
        }

    assert shown() == decimals
    await hass.config_entries.async_unload(entry.entry_id)
    for name in ids.values():
        registry.async_update_entity_options(
            name, "sensor", {"suggested_display_precision": 2, "display_precision": 3}
        )
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert shown() == decimals
    for name in ids.values():
        assert registry.async_get(name).options["sensor"]["display_precision"] == 3


async def test_options(hass: HomeAssistant, switch: Mock, entry) -> None:
    """The poll interval applies at once and is kept."""
    assert state(hass, "number", "power_cycle_wait") == "10"
    await act(hass, "number", "poll_interval", "set_value", value=5)
    assert entry.options == {"poll_interval": 5}
    assert entry.runtime_data.update_interval == timedelta(seconds=5)


@pytest.mark.parametrize(
    ("error", "kind", "key"),
    [
        (SwitchTimeoutError("t"), HomeAssistantError, "not_sent"),
        (LoginError("l"), HomeAssistantError, "login_refused"),
        (UnconfirmedError("u"), HomeAssistantError, "unconfirmed"),
        (UnconfirmedError("u", 3), HomeAssistantError, "switch_error"),
        (EasySmartError("e"), HomeAssistantError, "failed"),
        (ValueError("v"), ServiceValidationError, "failed"),
    ],
)
async def test_a_failed_change_says_what_is_known(
    hass: HomeAssistant, switch: Mock, entry, error, kind, key
) -> None:
    """Each library error has its own message."""
    switch.set_port.side_effect = error
    with pytest.raises(kind) as raised:
        await act(hass, "switch", "1_port", "turn_off")
    assert raised.value.translation_key == key
    # A timeout means that nothing was sent, so only that is tried again.
    assert switch.set_port.call_count == (2 if key == "not_sent" else 1)


async def test_one_lost_read_is_tried_again(
    hass: HomeAssistant, switch: Mock, entry
) -> None:
    """One lost packet does not make the switch unavailable."""
    switch.read.side_effect = [SwitchTimeoutError(), make_snapshot()]
    await poll(hass)
    assert state(hass, "switch", "1_port") == "on"
    library.discover.assert_not_called()


async def test_the_switch_is_found_at_a_new_address(
    hass: HomeAssistant, switch: Mock, entry
) -> None:
    """A switch that moved is recognised by its MAC address."""
    switch.read.side_effect = [SwitchTimeoutError()] * 2 + [make_snapshot()]
    library.discover.return_value = [Row(mac=MAC.upper(), address="192.0.2.99")]
    await poll(hass)
    assert entry.data["address"] == "192.0.2.99"
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert device.configuration_url == "http://192.0.2.99"
    assert state(hass, "switch", "1_port") == "on"


async def test_a_switch_behind_a_relay_is_followed(
    hass: HomeAssistant, switch: Mock, entry
) -> None:
    """The switch need not share a network with Home Assistant."""
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, "address": "198.51.100.10"}
    )
    switch.read.side_effect = [SwitchTimeoutError()] * 2 + [make_snapshot()]
    library.discover.return_value = [Row(mac=MAC, address="198.51.100.99")]
    await poll(hass)
    assert entry.data["address"] == "198.51.100.99"


async def test_a_silent_table_is_looked_for_again(
    hass: HomeAssistant, switch: Mock, entry
) -> None:
    """A table that answered before is not given up after one silence."""
    switch.read.side_effect = [make_snapshot(poe=False), make_snapshot()]
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass, "switch", "1_poe") == "on"


async def test_each_setup_read_can_miss_another_table(
    hass: HomeAssistant, switch: Mock, entry
) -> None:
    """A feature that answered once during setup gets its controls."""
    no_led = make_snapshot()
    no_led.led = None
    switch.read.side_effect = [no_led, make_snapshot(poe=False), make_snapshot()]
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass, "switch", "1_poe") == "on"
    assert state(hass, "switch", "led") == "on"


async def test_repeated_refusals_ask_for_the_login(
    hass: HomeAssistant, switch: Mock, entry
) -> None:
    """One refused poll is not enough to ask for a new password."""
    switch.read.side_effect = LoginError("no")
    coordinator = entry.runtime_data
    for asked in (0, 0, 1):
        await coordinator.async_refresh()
        await hass.async_block_till_done()
        assert len(hass.config_entries.flow.async_progress()) == asked


@pytest.fixture
def no_wait(hass: HomeAssistant, entry):
    """Shorten the waits of the power cycle."""
    hass.config_entries.async_update_entry(entry, options={"power_cycle_wait": 0})
    with (
        patch.object(coordinator, "POWER_ON_RETRY_SECONDS", 0),
        patch.object(coordinator, "POWER_ON_SECONDS", 0.2),
    ):
        yield


async def test_power_cycle(hass: HomeAssistant, switch: Mock, entry, no_wait) -> None:
    """PoE goes off, and on again after the wait."""
    switch.reset_mock()
    await act(hass, "button", "1_power_cycle", "press")
    assert switch.mock_calls == [OFF, ON, call.read()]


@pytest.mark.parametrize("error", [UnconfirmedError("u"), ValueError("v"), OSError()])
async def test_power_cycle_goes_on_after_a_failed_off(
    hass: HomeAssistant, switch: Mock, entry, no_wait, error
) -> None:
    """The port may be off all the same, so it is always turned on."""
    switch.set_poe_port.side_effect = [error, None]
    with pytest.raises(HomeAssistantError) as raised:
        await act(hass, "button", "1_power_cycle", "press")
    assert raised.value.__cause__ is error
    assert switch.set_poe_port.call_args == call(1, enabled=True)


async def test_power_cycle_tries_to_turn_on_again(
    hass: HomeAssistant, switch: Mock, entry, no_wait
) -> None:
    """No failure to turn on is the end, not even one from outside the library."""
    errors = [SwitchTimeoutError(), ValueError("no such port"), OSError("busy")]
    switch.set_poe_port.side_effect = [None, *errors, None]
    await act(hass, "button", "1_power_cycle", "press")
    assert switch.set_poe_port.mock_calls == [
        call(1, enabled=False),
        *[call(1, enabled=True)] * 4,
    ]


async def test_power_cycle_turns_on_when_off_was_never_sent(
    hass: HomeAssistant, switch: Mock, entry, no_wait
) -> None:
    """The port may have been off before, so it still ends up on."""
    switch.set_poe_port.side_effect = [SwitchTimeoutError("t")] * 2 + [None]
    with pytest.raises(HomeAssistantError) as raised:
        await act(hass, "button", "1_power_cycle", "press")
    assert raised.value.translation_key == "not_sent"
    assert switch.set_poe_port.mock_calls == [
        *[call(1, enabled=False)] * 2,
        call(1, enabled=True),
    ]


async def test_power_cycle_says_when_power_stays_off(
    hass: HomeAssistant, switch: Mock, entry, no_wait, caplog
) -> None:
    """The error names the port when every attempt fails."""
    fail_on = Mock(side_effect=SwitchTimeoutError("t"))
    fail_off = Mock(side_effect=UnconfirmedError("no answer to off"))
    switch.set_poe_port.side_effect = lambda port, *, enabled: (
        fail_on() if enabled else fail_off()
    )
    reading = make_snapshot()
    reading.poe_ports[0].enabled = False
    switch.read.return_value = reading
    with pytest.raises(HomeAssistantError) as raised:
        await act(hass, "button", "1_power_cycle", "press")
    assert raised.value.translation_key == "power_on_failed"
    assert raised.value.translation_placeholders == {"port": "1", "error": "t"}
    assert "no answer to off" in caplog.text
    assert state(hass, "switch", "1_poe") == "off"


async def test_power_cycle_outlives_its_caller(
    hass: HomeAssistant, switch: Mock, entry
) -> None:
    """Other calls work during the wait, and a cancelled caller changes nothing."""
    hass.config_entries.async_update_entry(entry, options={"power_cycle_wait": 1})
    caller = asyncio.create_task(entry.runtime_data.async_power_cycle(1))
    await asyncio.sleep(0.2)
    await act(hass, "switch", "2_port", "turn_off")
    assert switch.set_poe_port.mock_calls == [call(1, enabled=False)]
    caller.cancel()
    await asyncio.sleep(1.2)
    assert switch.set_poe_port.mock_calls[-1] == call(1, enabled=True)


async def test_stopping_ends_the_wait_and_turns_power_on(
    hass: HomeAssistant, switch: Mock, entry
) -> None:
    """Home Assistant does not stop while a power cycle holds a port off."""
    hass.config_entries.async_update_entry(entry, options={"power_cycle_wait": 60})
    caller = asyncio.create_task(entry.runtime_data.async_power_cycle(1))
    await asyncio.sleep(0.1)
    assert switch.set_poe_port.mock_calls == [call(1, enabled=False)]
    async with asyncio.timeout(5):
        await hass.async_stop(force=True)
    assert switch.set_poe_port.mock_calls[-1] == call(1, enabled=True)
    await caller


@pytest.mark.parametrize("action", ["async_reload", "async_remove"])
async def test_power_cycle_outlives_its_entry(
    hass: HomeAssistant, switch: Mock, entry, action
) -> None:
    """A reload or removal during the wait does not leave the port off."""
    hass.config_entries.async_update_entry(entry, options={"power_cycle_wait": 1})
    caller = asyncio.create_task(entry.runtime_data.async_power_cycle(1))
    await asyncio.sleep(0.1)
    await getattr(hass.config_entries, action)(entry.entry_id)
    assert switch.set_poe_port.mock_calls == [call(1, enabled=False)]
    await caller
    assert switch.set_poe_port.mock_calls[-1] == call(1, enabled=True)


async def test_a_table_that_goes_silent_leaves_the_others_working(
    hass: HomeAssistant, switch: Mock, entry
) -> None:
    """The switch is opened again after a failed poll."""
    switch.read.side_effect = SwitchTimeoutError()
    await poll(hass)
    assert state(hass, "switch", "1_port") == "unavailable"
    # A newly opened switch leaves out the tables that do not answer.
    fresh = Mock()
    fresh.read.return_value = make_snapshot(poe=False)
    library.Switch.return_value = fresh
    await poll(hass)
    assert state(hass, "switch", "1_port") == "on"
    assert state(hass, "switch", "1_poe") == "unknown"


async def test_a_press_during_an_outage_gives_an_error(
    hass: HomeAssistant, switch: Mock, entry
) -> None:
    """Home Assistant would skip an unavailable button without a word."""
    switch.read.side_effect = SwitchTimeoutError()
    await poll(hass)
    switch.restart.side_effect = SwitchTimeoutError()
    with pytest.raises(HomeAssistantError) as raised:
        await act(hass, "button", "restart", "press")
    assert raised.value.translation_key == "not_sent"


async def test_recovery_without_an_address_says_so(
    hass: HomeAssistant, switch: Mock, entry
) -> None:
    """The library only gives the name of the setting."""
    switch.set_poe_recovery_port.side_effect = ValueError("(InvalidTarget)")
    with pytest.raises(ServiceValidationError) as raised:
        await act(hass, "switch", "1_port_recovery", "turn_on")
    assert raised.value.translation_key == "recovery_needs_address"


async def test_an_adapter_without_a_mac_address_is_skipped(
    hass: HomeAssistant, tmp_path: Path
) -> None:
    """The library only takes MAC addresses of six bytes."""
    macs = {"tun0": "", "ip6": "00:" * 15 + "00", "eth0": "02:00:00:00:00:01"}
    adapters = []
    for name, mac in macs.items():
        (tmp_path / name).mkdir()
        (tmp_path / name / "address").write_text(f"{mac}\n")
        ip = {"address": "192.0.2.1", "network_prefix": 24}
        adapters.append({"name": name, "default": False, "enabled": True, "ipv4": [ip]})
    with (
        patch.object(
            connection.network, "async_get_adapters", AsyncMock(return_value=adapters)
        ),
        patch.object(
            connection,
            "Path",
            lambda path: tmp_path / path.removeprefix("/sys/class/net/"),
        ),
    ):
        found = await async_get_interfaces(hass)
    assert [interface.mac for interface in found] == ["02:00:00:00:00:01"]


async def test_diagnostics_hold_no_credentials_or_mac(
    hass: HomeAssistant, hass_client, entry
) -> None:
    """A diagnostics file can be attached to a public issue."""
    assert await async_setup_component(hass, "diagnostics", {})
    result = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    assert result["snapshot"]["info"]["model"] == "TL-SG108PE"
    assert not any(secret in str(result) for secret in (MAC, "admin", "secret"))
