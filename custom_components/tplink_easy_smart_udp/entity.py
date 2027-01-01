"""Entities described by a field of the library's snapshot."""

from collections.abc import Callable, Coroutine, Iterable
from dataclasses import dataclass
from typing import Any

from homeassistant.const import CONF_MAC
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import ChildDeviceInfo, DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import EasySmartConfigEntry, EasySmartCoordinator


@dataclass(frozen=True, kw_only=True)
class EasySmartDescription(EntityDescription):
    """Where a value comes from and how to change it."""

    table: str
    """Snapshot field. An entity exists for each row the switch reports."""
    field: str | None = None
    """Attribute of the row. None when the row is the value."""
    method: str = ""
    """Library method that changes the value."""
    argument: str | None = None
    """Argument of that method, when it is not named like the field."""
    per_port: bool = True
    """False for one entity that covers every row."""


class EasySmartEntity(CoordinatorEntity[EasySmartCoordinator]):
    """One value or action of a switch or a port."""

    _attr_has_entity_name = True
    entity_description: EasySmartDescription

    def __init__(
        self,
        coordinator: EasySmartCoordinator,
        description: EasySmartDescription,
        port: int | None,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self.port = port
        self._attr_translation_key = description.key
        mac = coordinator.config_entry.data[CONF_MAC]
        if port is None:
            self._attr_unique_id = f"{mac}_{description.key}"
            self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, mac)})
        else:
            self._attr_unique_id = f"{mac}_{port}_{description.key}"
            self._attr_device_info = ChildDeviceInfo(
                identifiers={(DOMAIN, f"{mac}_{port}")},
                parent_device_id=coordinator.device_id,
                translation_key="port",
                translation_placeholders={"port": str(port)},
            )

    @property
    def reported(self) -> Any:
        """Return the value the switch reported last."""
        row = self.coordinator.rows(self.entity_description.table).get(self.port)
        if row is None or self.entity_description.field is None:
            return row
        return getattr(row, self.entity_description.field)

    async def async_set(self, value: Any) -> None:
        """Change the value on the switch."""
        description = self.entity_description
        await self.coordinator.async_change(
            description.method,
            *(() if self.port is None else (self.port,)),
            **{description.argument or description.field: value},
        )


def platform_setup(
    *groups: tuple[type[EasySmartEntity], Iterable[EasySmartDescription]],
) -> Callable[..., Coroutine[Any, Any, None]]:
    """Create a platform's entities for everything the switch reports."""

    async def async_setup_entry(
        hass: HomeAssistant,
        entry: EasySmartConfigEntry,
        async_add_entities: AddConfigEntryEntitiesCallback,
    ) -> None:
        coordinator = entry.runtime_data
        async_add_entities(
            kind(coordinator, description, port)
            for kind, descriptions in groups
            for description in descriptions
            if (rows := coordinator.rows(description.table))
            for port in (rows if description.per_port else (None,))
        )

    return async_setup_entry
