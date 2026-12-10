"""Legacy overview plus four numeric fuel-price sensors."""

import json

import voluptuous as vol

from homeassistant.components.sensor import PLATFORM_SCHEMA, SensorEntity, SensorStateClass
from homeassistant.const import CONF_NAME, CONF_REGION
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import canonical_region
from .const import (
    CONF_SOURCE, CONF_TIPS_MODE, DEFAULT_SOURCE, DEFAULT_TIPS_MODE,
    DOMAIN, FUEL_NAMES, ICON, SOURCES, TIPS_MODES, UPDATE_INTERVAL, VERSION, source_settings,
)
from .coordinator import OilPriceDataUpdateCoordinator

__version__ = VERSION
SCAN_INTERVAL = UPDATE_INTERVAL

PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend({
    vol.Required(CONF_NAME): cv.string,
    vol.Required(CONF_REGION): cv.string,
    vol.Optional(CONF_SOURCE, default=DEFAULT_SOURCE): vol.In(SOURCES),
    vol.Optional(CONF_TIPS_MODE, default=DEFAULT_TIPS_MODE): vol.In(TIPS_MODES),
})


def _entities(coordinator, name, region, config_entry=None):
    return [OilPriceSensor(coordinator, name)] + [
        OilPriceFuelSensor(coordinator, name, region, key, config_entry)
        for key in FUEL_NAMES
    ]


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Add all entities after the entry's single initial refresh."""
    config = config_entry.data
    async_add_entities(_entities(
        config_entry.runtime_data, config[CONF_NAME], config[CONF_REGION], config_entry
    ))


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    """Keep the legacy YAML platform without creating a config entry."""
    source, tips_mode = source_settings(config)
    coordinator = OilPriceDataUpdateCoordinator(
        hass, config[CONF_NAME], config[CONF_REGION], source=source, tips_mode=tips_mode
    )
    await coordinator.async_refresh()
    async_add_entities(_entities(coordinator, config[CONF_NAME], config[CONF_REGION]))


class OilPriceSensor(CoordinatorEntity, SensorEntity):
    """Keep the overview's existing name, ID generation and attributes."""

    _attr_icon = ICON
    _attr_has_entity_name = False

    def __init__(self, coordinator, name):
        super().__init__(coordinator)
        self._attr_name = name
        # Deliberately no unique_id: existing overview IDs must not migrate.

    @property
    def native_value(self):
        if not self.available:
            return "Unavailable"
        return (self.coordinator.data or {}).get("state")

    @property
    def extra_state_attributes(self):
        entries = {
            key: value for key, value in (self.coordinator.data or {}).items()
            if key != "state"
        }
        entries["update_time"] = self.coordinator.last_attempt_time
        entries["source"] = self.coordinator.source
        entries["source_url"] = self.coordinator.source_url
        entries["status"] = "online" if self.available else "offline"
        if not self.available and self.coordinator.last_exception is not None:
            entries["error"] = str(self.coordinator.last_exception)
        return entries


class OilPriceFuelSensor(CoordinatorEntity, SensorEntity):
    """One numeric measurement, with no changing diagnostic attributes."""

    _attr_icon = ICON
    _attr_has_entity_name = False
    _attr_native_unit_of_measurement = "元/升"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2
    _attr_entity_registry_enabled_default = True

    def __init__(self, coordinator, name, region, key, config_entry=None):
        super().__init__(coordinator)
        self._fuel_key = key
        self._attr_name = f"{name} {FUEL_NAMES[key]}"
        if config_entry is None:
            # JSON preserves the tuple boundaries, even if names contain ':' etc.
            identity = json.dumps([canonical_region(region), name], ensure_ascii=False)
            self._attr_unique_id = f"yaml:{identity}:{key}"
        else:
            self._attr_unique_id = f"{config_entry.entry_id}:{key}"
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, config_entry.entry_id)},
                name=name,
                manufacturer="OilPrice",
                model="Regional fuel prices",
            )

    @property
    def native_value(self):
        value = (self.coordinator.data or {}).get(self._fuel_key)
        return float(value) if value is not None else None
