"""Set up a switch."""

import asyncio
from collections.abc import Mapping
import logging
from typing import Any

import probatio

from homeassistant.config_entries import (
    SOURCE_REAUTH,
    SOURCE_USER,
    ConfigFlow,
    ConfigFlowResult,
)
from homeassistant.const import CONF_ADDRESS, CONF_MAC, CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .connection import async_discover, async_log_in
from .const import DOMAIN
from .library import EasySmartError, LoginError

_LOGGER = logging.getLogger(__name__)

CONF_SWITCH = "switch"
MANUAL = "manual"


class EasySmartConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a switch, or change its address and login."""

    def __init__(self) -> None:
        self._data: dict[str, Any] = {CONF_USERNAME: "admin"}
        self._ask: tuple[str, ...] = ()
        self._title = ""
        self._login: asyncio.Task | None = None
        self._errors: dict[str, str] = {}
        self._error = ""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick a switch from the network."""
        if user_input is None:
            try:
                found = await async_discover(self.hass)
            except EasySmartError as err:
                _LOGGER.warning("Could not search for switches: %s", err)
                found = []
            options = {
                f"{info.address} {mac}": SelectOptionDict(
                    value=f"{info.address} {mac}",
                    label=f"{info.name or info.model or mac} ({info.address})",
                )
                for info in found
                if (mac := format_mac(info.mac)) not in self._async_current_ids()
            }
            if options:
                schema = {
                    probatio.Required(CONF_SWITCH): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                *options.values(),
                                SelectOptionDict(value=MANUAL, label=MANUAL),
                            ],
                            translation_key=CONF_SWITCH,
                        )
                    )
                }
                return self.async_show_form(
                    step_id="user", data_schema=probatio.Schema(schema)
                )
        if user_input is None or user_input[CONF_SWITCH] == MANUAL:
            self._ask = (CONF_ADDRESS, CONF_MAC)
        else:
            address, mac = user_input[CONF_SWITCH].split()
            self._data |= {CONF_ADDRESS: address, CONF_MAC: mac}
        return await self.async_step_connect()

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Ask for the login again."""
        self._data = dict(entry_data)
        return await self.async_step_connect()

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address or login."""
        self._data = dict(self._get_reconfigure_entry().data)
        self._ask = (CONF_ADDRESS,)
        return await self.async_step_connect()

    async def async_step_connect(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the login, and for the address when it is not known."""
        if user_input is not None:
            self._data |= user_input
            self._data[CONF_MAC] = format_mac(self._data[CONF_MAC])
            if self.source == SOURCE_USER:
                await self.async_set_unique_id(self._data[CONF_MAC])
                self._abort_if_unique_id_configured()
            return await self.async_step_login()
        schema = probatio.Schema(
            {
                **{probatio.Required(key): str for key in self._ask},
                probatio.Required(CONF_USERNAME): str,
                probatio.Required(CONF_PASSWORD): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
            }
        )
        suggested = {k: v for k, v in self._data.items() if k != CONF_PASSWORD}
        return self.async_show_form(
            step_id="connect",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=self._errors,
            description_placeholders={"error": self._error},
        )

    async def async_step_login(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Try the login methods. Each can take a while to time out."""
        if self._login is None:
            self._login = self.hass.async_create_task(
                async_log_in(self.hass, self._data)
            )
        if not self._login.done():
            return self.async_show_progress(
                step_id="login", progress_action="login", progress_task=self._login
            )
        login, self._login = self._login, None
        try:
            self._data, snapshot = login.result()
        except (EasySmartError, ValueError) as err:
            # The library raises ValueError for an address it cannot use.
            refused = isinstance(err, LoginError)
            self._errors = {"base": "invalid_auth" if refused else "cannot_connect"}
            self._error = str(err)
            return self.async_show_progress_done(next_step_id="connect")
        self._title = snapshot.info.name or snapshot.info.model or self._data[CONF_MAC]
        return self.async_show_progress_done(next_step_id="finish")

    async def async_step_finish(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Save the login that worked."""
        if self.source == SOURCE_USER:
            return self.async_create_entry(title=self._title, data=self._data)
        entry = (
            self._get_reauth_entry()
            if self.source == SOURCE_REAUTH
            else self._get_reconfigure_entry()
        )
        return self.async_update_reload_and_abort(entry, data_updates=self._data)
