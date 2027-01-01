"""The device that auto-recovery pings."""

from dataclasses import dataclass

from homeassistant.components.text import TextEntity, TextEntityDescription
from homeassistant.const import EntityCategory

from .entity import EasySmartDescription, EasySmartEntity, platform_setup

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class EasySmartTextDescription(EasySmartDescription, TextEntityDescription):
    """A setting typed as text."""

    entity_category: EntityCategory | None = EntityCategory.CONFIG


TEXTS = (
    EasySmartTextDescription(
        key="recovery_target",
        table="poe_recovery_ports",
        field="target",
        method="set_poe_recovery_port",
    ),
)


class EasySmartText(EasySmartEntity, TextEntity):
    """An IPv4 address. Empty when there is none."""

    entity_description: EasySmartTextDescription

    @property
    def native_value(self) -> str:
        return self.reported or ""

    async def async_set_value(self, value: str) -> None:
        await self.async_set(value or "0.0.0.0")


async_setup_entry = platform_setup((EasySmartText, TEXTS))
