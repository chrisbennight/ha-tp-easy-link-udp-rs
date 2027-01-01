"""Actions."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.button import (
    ButtonDeviceClass,
    ButtonEntity,
    ButtonEntityDescription,
)
from homeassistant.const import EntityCategory

from .coordinator import EasySmartCoordinator
from .entity import EasySmartDescription, EasySmartEntity, platform_setup

# A power cycle waits for seconds, and must not hold up other buttons.
PARALLEL_UPDATES = 0


async def _cable_test(coordinator: EasySmartCoordinator, port: int) -> None:
    result = await coordinator.async_change("cable_test", port)
    coordinator.cable_results[port] = result
    coordinator.async_update_listeners()


@dataclass(frozen=True, kw_only=True)
class EasySmartButtonDescription(EasySmartDescription, ButtonEntityDescription):
    """An action."""

    press: Callable[[EasySmartCoordinator, Any], Awaitable[None]]


BUTTONS = (
    EasySmartButtonDescription(
        key="power_cycle",
        table="poe_ports",
        press=lambda coordinator, port: coordinator.async_power_cycle(port),
    ),
    EasySmartButtonDescription(
        key="cable_test",
        table="ports",
        press=_cable_test,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    EasySmartButtonDescription(
        key="restart",
        table="info",
        press=lambda coordinator, _: coordinator.async_change("restart", save=True),
        device_class=ButtonDeviceClass.RESTART,
        entity_category=EntityCategory.CONFIG,
    ),
    EasySmartButtonDescription(
        key="clear_counters",
        table="counters",
        per_port=False,
        press=lambda coordinator, _: coordinator.async_change("clear_counters"),
        entity_category=EntityCategory.CONFIG,
    ),
)


class EasySmartButton(EasySmartEntity, ButtonEntity):
    """An action."""

    entity_description: EasySmartButtonDescription

    @property
    def available(self) -> bool:
        """Accept a press at any time.

        Home Assistant skips unavailable entities without saying so, and a
        failed press raises an error.
        """
        return True

    async def async_press(self) -> None:
        await self.entity_description.press(self.coordinator, self.port)


async_setup_entry = platform_setup((EasySmartButton, BUTTONS))
