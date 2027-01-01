"""Poll one switch and send its changes."""

import asyncio
from contextlib import suppress
from datetime import timedelta
from functools import partial
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, CONF_MAC, EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
    UpdateFailedUnreachable,
)

from .connection import async_discover, async_open_switch, known_tables
from .const import (
    CONF_CYCLE_WAIT,
    CONF_POLL_INTERVAL,
    CONF_TABLES,
    DEFAULT_OPTIONS,
    DOMAIN,
)
from .library import (
    CableResult,
    EasySmartError,
    LoginError,
    Snapshot,
    Switch,
    SwitchTimeoutError,
    UnconfirmedError,
)

_LOGGER = logging.getLogger(__name__)

POWER_ON_SECONDS = 300
POWER_ON_RETRY_SECONDS = 5

type EasySmartConfigEntry = ConfigEntry[EasySmartCoordinator]


def _error(err: Exception) -> HomeAssistantError:
    """Explain a failed change."""
    kind: type[HomeAssistantError] = HomeAssistantError
    key = "failed"
    if isinstance(err, ValueError):
        kind = ServiceValidationError
    elif isinstance(err, SwitchTimeoutError):
        key = "not_sent"
    elif isinstance(err, LoginError):
        key = "login_refused"
    elif isinstance(err, UnconfirmedError):
        key = "unconfirmed" if err.status is None else "switch_error"
    return kind(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders={
            "error": str(err),
            "status": str(getattr(err, "status", "")),
        },
    )


class EasySmartCoordinator(DataUpdateCoordinator[Snapshot]):
    """The only user of one switch."""

    config_entry: EasySmartConfigEntry

    def __init__(self, hass: HomeAssistant, entry: EasySmartConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=entry.title,
            config_entry=entry,
            request_refresh_debouncer=Debouncer(
                hass, _LOGGER, cooldown=1, immediate=True
            ),
        )
        self.device_id = ""
        self.cable_results: dict[int, CableResult] = {}
        self._switch: Switch | None = None
        self._opened = False
        self._refusals = 0
        self.apply_poll_interval()

    def option(self, key: str) -> int:
        """Return a setting of the integration itself."""
        return self.config_entry.options.get(key, DEFAULT_OPTIONS[key])

    def apply_poll_interval(self) -> None:
        """Use the chosen poll interval from the next poll on."""
        self.update_interval = timedelta(seconds=self.option(CONF_POLL_INTERVAL))

    def rows(self, table: str) -> dict[int | None, Any]:
        """Return a table by port. Values of the switch itself are under None."""
        value = getattr(self.data, table)
        if value is None or isinstance(value, dict):
            return value or {}
        if isinstance(value, list):
            return {row.port: row for row in value}
        return {None: value}

    async def _async_update_data(self) -> Snapshot:
        try:
            snapshot = await self._async_read()
        except LoginError as err:
            # A switch can refuse a login for reasons other than the password.
            # Polling goes on, so a passing refusal clears itself.
            self._refusals += 1
            if self._refusals == 3 or self.data is None:
                self.config_entry.async_start_reauth(self.hass)
            raise UpdateFailed(str(err)) from err
        except SwitchTimeoutError as err:
            raise UpdateFailedUnreachable(str(err)) from err
        except EasySmartError as err:
            raise UpdateFailed(str(err)) from err
        self._refusals = 0
        return snapshot

    async def _async_read(self) -> Snapshot:
        """Read, allowing for one lost packet and a changed address."""
        for _ in range(2):
            try:
                if not self._opened:
                    return await self._async_open()
                return await self._async_call("read")
            except SwitchTimeoutError as err:
                timeout = err
        # One table that went silent fails the whole read. Opening the switch
        # again next time finds out which tables still answer.
        self._opened = False
        if not await self._async_follow():
            raise timeout
        return await self._async_open()

    async def _async_open(self) -> Snapshot:
        """Open the switch and look for its tables.

        The library remembers a table that stayed silent as missing, so look
        again when one that answered before is not there. Each look can miss a
        different table, and a table seen only once still counts.
        """
        self._opened = False
        data = self.config_entry.data
        for _ in range(3):
            self._switch = await async_open_switch(self.hass, data)
            snapshot = await self._async_call("read")
            tables = known_tables(data, snapshot)
            data = {**data, CONF_TABLES: tables}
            if all(getattr(snapshot, table) is not None for table in tables):
                break
        self._update_entry({CONF_TABLES: tables})
        self._opened = True
        return snapshot

    async def async_look_again(self) -> None:
        """Read now, and look for the tables that were silent."""
        self._opened = False
        await self.async_refresh()

    async def _async_follow(self) -> bool:
        """Look for the switch at a new address."""
        data = self.config_entry.data
        for info in await async_discover(self.hass, near=data[CONF_ADDRESS]):
            if (
                dr.format_mac(info.mac) == data[CONF_MAC]
                and info.address != data[CONF_ADDRESS]
            ):
                self._update_entry({CONF_ADDRESS: info.address})
                if self.device_id:
                    dr.async_get(self.hass).async_update_device(
                        self.device_id, configuration_url=f"http://{info.address}"
                    )
                return True
        return False

    def _update_entry(self, changes: dict[str, Any]) -> None:
        self.hass.config_entries.async_update_entry(
            self.config_entry, data={**self.config_entry.data, **changes}
        )

    async def _async_call(self, method: str, *args: Any, **kwargs: Any) -> Any:
        """Call the library, which blocks."""
        return await self.hass.async_add_executor_job(
            partial(getattr(self._switch, method), *args, **kwargs)
        )

    async def _async_send(self, method: str, *args: Any, **kwargs: Any) -> Any:
        """Send a change or action.

        A timeout means that the change itself was never sent, so it is safe to
        make up for one lost packet.
        """
        try:
            return await self._async_call(method, *args, **kwargs)
        except SwitchTimeoutError:
            return await self._async_call(method, *args, **kwargs)

    async def async_change(self, method: str, *args: Any, **kwargs: Any) -> Any:
        """Send one change or action, then read the result."""
        try:
            return await self._async_send(method, *args, **kwargs)
        except (EasySmartError, OSError, ValueError) as err:
            raise _error(err) from err
        finally:
            await self.async_request_refresh()

    async def async_power_cycle(self, port: int) -> None:
        """Turn PoE off and on again, even if the caller goes away."""
        stopping = asyncio.Event()
        cycle = self.hass.async_create_task(
            self._async_power_cycle(port, stopping), f"{DOMAIN} power cycle port {port}"
        )

        async def finish(_: Event) -> None:
            # Home Assistant waits for this listener, but not for the cycle.
            stopping.set()
            await asyncio.wait([cycle])

        unsubscribe = self.hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, finish)
        cycle.add_done_callback(lambda _: unsubscribe())
        await asyncio.shield(cycle)

    async def _async_power_cycle(self, port: int, stopping: asyncio.Event) -> None:
        off_error = None
        try:
            await self._async_send("set_poe_port", port, enabled=False)
        except Exception as err:  # noqa: BLE001
            # The port may be off all the same.
            off_error = err
            _LOGGER.warning("Turning off PoE on port %s failed: %r", port, err)
        with suppress(TimeoutError):
            async with asyncio.timeout(self.option(CONF_CYCLE_WAIT)):
                await stopping.wait()
        # A switch that is restarting needs minutes before it answers again.
        give_up = self.hass.loop.time() + POWER_ON_SECONDS
        while True:
            try:
                await self._async_call("set_poe_port", port, enabled=True)
                break
            except Exception as err:
                if self.hass.loop.time() >= give_up:
                    await self.async_request_refresh()
                    raise HomeAssistantError(
                        translation_domain=DOMAIN,
                        translation_key="power_on_failed",
                        translation_placeholders={"port": str(port), "error": str(err)},
                    ) from err
                await asyncio.sleep(POWER_ON_RETRY_SECONDS)
        await self.async_request_refresh()
        if off_error:
            raise _error(off_error) from off_error
