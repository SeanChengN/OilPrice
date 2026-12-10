"""The OilPrice integration."""
import logging
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN, source_settings
from .coordinator import OilPriceDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)

async def async_setup(hass: HomeAssistant, config: dict):
    """Set up the OilPrice component from YAML."""
    return True

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry):
    """Set up OilPrice from a config entry."""
    _LOGGER.info("Setting up OilPrice entry: %s", entry.title)

    source, tips_mode = source_settings(entry.data, entry.options)
    coordinator = OilPriceDataUpdateCoordinator(
        hass, entry.data["name"], entry.data["region"], config_entry=entry,
        source=source, tips_mode=tips_mode,
    )
    # Match the legacy setup behavior: a remote outage creates unavailable
    # entities instead of preventing the config entry from loading.
    await coordinator.async_refresh()
    entry.runtime_data = coordinator
    try:
        await hass.config_entries.async_forward_entry_setups(entry, ["sensor"])
        entry.async_on_unload(entry.add_update_listener(async_update_options))
    except Exception:
        await coordinator.async_shutdown()
        raise
    
    return True

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry):
    """Unload a config entry."""
    _LOGGER.info("Unloading OilPrice entry: %s", entry.title)
    
    unload_ok = await hass.config_entries.async_unload_platforms(entry, ["sensor"])
    if unload_ok:
        await entry.runtime_data.async_shutdown()
        entry.runtime_data = None
    
    return unload_ok

async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry):
    """Reload config entry."""
    _LOGGER.info("Reloading OilPrice entry: %s", entry.title)
    return await hass.config_entries.async_reload(entry.entry_id)


async def async_update_options(hass: HomeAssistant, entry: ConfigEntry):
    """Reload into a fresh source-specific snapshot after options change."""
    await hass.config_entries.async_reload(entry.entry_id)
