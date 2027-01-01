"""TP-Link Easy Smart switches over UDP."""

from homeassistant.const import CONF_ADDRESS, CONF_MAC, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN
from .coordinator import EasySmartConfigEntry, EasySmartCoordinator

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TEXT,
]


async def async_setup_entry(hass: HomeAssistant, entry: EasySmartConfigEntry) -> None:
    """Set up one switch."""
    coordinator = entry.runtime_data = EasySmartCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    info = coordinator.data.info
    mac = entry.data[CONF_MAC]
    coordinator.device_id = (
        dr.async_get(hass)
        .async_get_or_create(
            config_entry_id=entry.entry_id,
            configuration_url=f"http://{entry.data[CONF_ADDRESS]}",
            connections={(dr.CONNECTION_NETWORK_MAC, mac)},
            identifiers={(DOMAIN, mac)},
            manufacturer="TP-Link",
            model=info.model,
            name=info.name or entry.title,
            hw_version=info.hardware,
            sw_version=info.firmware,
        )
        .id
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


async def async_unload_entry(hass: HomeAssistant, entry: EasySmartConfigEntry) -> None:
    """Unload one switch."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
