"""Diagnostics without credentials or MAC addresses."""

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_MAC, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from .coordinator import EasySmartConfigEntry

TO_REDACT = {CONF_MAC, CONF_PASSWORD, CONF_USERNAME}


def _as_data(value: Any) -> Any:
    """Turn the library's objects into plain data."""
    if isinstance(value, list):
        return [_as_data(item) for item in value]
    if value is None or isinstance(value, bool | int | float | str | dict):
        return value
    return {
        name: _as_data(getattr(value, name))
        for name in dir(value)
        if not name.startswith("_")
    }


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: EasySmartConfigEntry
) -> dict[str, Any]:
    """Return the settings and the last snapshot."""
    return async_redact_data(
        {
            "data": dict(entry.data),
            "options": dict(entry.options),
            "snapshot": _as_data(entry.runtime_data.data),
        },
        TO_REDACT,
    )
