"""Settings with a list of choices."""

from dataclasses import dataclass

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory

from .entity import EasySmartDescription, EasySmartEntity, platform_setup

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class EasySmartSelectDescription(EasySmartDescription, SelectEntityDescription):
    """A setting with a list of choices."""

    entity_category: EntityCategory | None = EntityCategory.CONFIG


SELECTS = (
    EasySmartSelectDescription(
        key="speed",
        table="ports",
        field="speed",
        method="set_port",
        options=["auto", "10-half", "10-full", "100-half", "100-full", "1000-full"],
    ),
    EasySmartSelectDescription(
        key="poe_priority",
        table="poe_ports",
        field="priority",
        method="set_poe_port",
        options=["high", "middle", "low"],
    ),
)


class EasySmartSelect(EasySmartEntity, SelectEntity):
    """A setting with a list of choices."""

    entity_description: EasySmartSelectDescription

    @property
    def current_option(self) -> str | None:
        """Return the setting. Codes outside the list show as unknown."""
        return self.reported

    async def async_select_option(self, option: str) -> None:
        await self.async_set(option)


async_setup_entry = platform_setup((EasySmartSelect, SELECTS))
