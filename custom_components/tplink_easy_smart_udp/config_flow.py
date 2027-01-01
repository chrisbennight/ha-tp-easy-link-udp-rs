"""Set up a switch."""

from homeassistant.config_entries import ConfigFlow

from .const import DOMAIN


class EasySmartConfigFlow(ConfigFlow, domain=DOMAIN):
    """Trial placeholder."""
