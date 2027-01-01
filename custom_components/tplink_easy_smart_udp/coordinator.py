"""Poll one switch and send its changes."""

from functools import partial
import logging
from typing import override

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, CONF_MAC
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
    UpdateFailedUnreachable,
)
from datetime import timedelta

from .connection import async_discover, async_open_switch
from .const import DOMAIN
from .library import EasySmartError, LoginError, Snapshot, Switch, SwitchTimeoutError

_LOGGER = logging.getLogger(__name__)

type EasySmartConfigEntry = ConfigEntry[EasySmartCoordinator]


class EasySmartCoordinator(DataUpdateCoordinator[Snapshot]):
    """The only user of one switch."""

    config_entry: EasySmartConfigEntry
    switch: Switch

    def __init__(self, hass: HomeAssistant, entry: EasySmartConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=entry.title,
            config_entry=entry,
            update_interval=timedelta(seconds=30),
        )
        self._refusals = 0

    @override
    async def _async_update_data(self) -> Snapshot:
        try:
            if self.data is None:
                self.switch = await async_open_switch(self.hass, self.config_entry.data)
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
        try:
            return await self.hass.async_add_executor_job(self.switch.read)
        except SwitchTimeoutError:
            try:
                return await self.hass.async_add_executor_job(self.switch.read)
            except SwitchTimeoutError:
                if not await self._async_follow():
                    raise
        return await self.hass.async_add_executor_job(self.switch.read)

    async def _async_follow(self) -> bool:
        """Look for the switch at a new address."""
        data = self.config_entry.data
        for info in await async_discover(self.hass, near=data[CONF_ADDRESS]):
            if (
                format_mac(info.mac) == data[CONF_MAC]
                and info.address != data[CONF_ADDRESS]
            ):
                data = {**data, CONF_ADDRESS: info.address}
                self.hass.config_entries.async_update_entry(
                    self.config_entry, data=data
                )
                self.switch = await async_open_switch(self.hass, data)
                return True
        return False
