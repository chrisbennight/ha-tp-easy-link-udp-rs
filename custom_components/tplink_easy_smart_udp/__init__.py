"""TP-Link Easy Smart switches over UDP."""

from homeassistant.core import HomeAssistant

from .coordinator import EasySmartConfigEntry, EasySmartCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: EasySmartConfigEntry) -> None:
    """Set up one switch."""
    entry.runtime_data = EasySmartCoordinator(hass, entry)
    await entry.runtime_data.async_config_entry_first_refresh()


async def async_unload_entry(hass: HomeAssistant, entry: EasySmartConfigEntry) -> None:
    """Unload one switch."""
