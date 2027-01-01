"""Settings that are on or off."""

from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .const import DOMAIN
from .entity import EasySmartDescription, EasySmartEntity, platform_setup

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class EasySmartSwitchDescription(EasySmartDescription, SwitchEntityDescription):
    """A setting with two values."""

    entity_category: EntityCategory | None = EntityCategory.CONFIG
    on: Any = True
    off: Any = False


SWITCHES = (
    EasySmartSwitchDescription(
        key="port",
        # Takes the name of its port.
        name=None,
        table="ports",
        field="enabled",
        method="set_port",
        entity_category=None,
    ),
    EasySmartSwitchDescription(
        key="poe",
        table="poe_ports",
        field="enabled",
        method="set_poe_port",
        entity_category=None,
    ),
    EasySmartSwitchDescription(
        key="flow_control", table="ports", field="flow_control", method="set_port"
    ),
    EasySmartSwitchDescription(
        key="automatic_power_limit",
        table="poe_ports",
        field="limit_w",
        method="set_poe_port",
        # The highest limit a port can have takes the place of automatic.
        on="auto",
        off=30.0,
    ),
    EasySmartSwitchDescription(
        key="extended_range",
        table="poe_extended",
        method="set_poe_extended",
        argument="enabled",
    ),
    EasySmartSwitchDescription(
        key="port_recovery",
        table="poe_recovery_ports",
        field="enabled",
        method="set_poe_recovery_port",
    ),
    EasySmartSwitchDescription(
        key="recovery",
        table="poe_recovery_enabled",
        method="set_poe_recovery",
        argument="enabled",
    ),
    EasySmartSwitchDescription(
        key="led", table="led", method="set_led", argument="enabled"
    ),
)


class EasySmartSwitch(EasySmartEntity, SwitchEntity):
    """A setting that is on or off."""

    entity_description: EasySmartSwitchDescription

    @property
    def is_on(self) -> bool | None:
        return (
            None
            if self.reported is None
            else self.reported == self.entity_description.on
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        try:
            await self.async_set(self.entity_description.on)
        except HomeAssistantError as err:
            # The library's name for auto-recovery without an address.
            if "InvalidTarget" not in str(err.__cause__):
                raise
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="recovery_needs_address"
            ) from err

    async def async_turn_off(self, **kwargs: Any) -> None:
        off = self.entity_description.off
        if off is not False:
            # Another change may have set a lower limit since the last poll.
            await self.coordinator.async_look_again()
            if not self.available or self.is_on is None:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="not_sent"
                )
        # A limit that is a number already stays as it is.
        if off is False or self.is_on:
            await self.async_set(off)


async_setup_entry = platform_setup((EasySmartSwitch, SWITCHES))
