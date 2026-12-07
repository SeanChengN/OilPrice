"""Shared OilPrice metadata."""

from datetime import timedelta

DOMAIN = "oilprice"
VERSION = "1.1.0"
UPDATE_INTERVAL = timedelta(hours=8)
ICON = "mdi:gas-station"
FUEL_NAMES = {
    "92": "92号汽油",
    "95": "95号汽油",
    "98": "98号汽油",
    "0": "0号柴油",
}
