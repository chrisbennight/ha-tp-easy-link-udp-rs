"""Whether a port has a link."""

from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory

from .entity import EasySmartDescription, EasySmartEntity, platform_setup


@dataclass(frozen=True, kw_only=True)
class EasySmartBinarySensorDescription(
    EasySmartDescription, BinarySensorEntityDescription
):
    """A reading that is on or off."""


LINK = EasySmartBinarySensorDescription(
    key="link",
    table="ports",
    field="link",
    device_class=BinarySensorDeviceClass.CONNECTIVITY,
    entity_category=EntityCategory.DIAGNOSTIC,
)


class EasySmartLink(EasySmartEntity, BinarySensorEntity):
    """Whether a port has a link."""

    entity_description: EasySmartBinarySensorDescription

    @property
    def is_on(self) -> bool | None:
        return None if self.reported is None else self.reported != "down"


async_setup_entry = platform_setup((EasySmartLink, (LINK,)))
