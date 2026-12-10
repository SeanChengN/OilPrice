"""Shared OilPrice metadata."""

from datetime import timedelta

DOMAIN = "oilprice"
VERSION = "1.2.0"
UPDATE_INTERVAL = timedelta(hours=8)
ICON = "mdi:gas-station"
CONF_SOURCE = "source"
CONF_TIPS_MODE = "tips_mode"
SOURCE_HUANGJINJIAGE = "huangjinjiage"
SOURCE_QIYOUJIAGE = "qiyoujiage"
SOURCES = (SOURCE_HUANGJINJIAGE, SOURCE_QIYOUJIAGE)
DEFAULT_SOURCE = SOURCE_HUANGJINJIAGE
TIPS_MODES = ("concise", "full")
DEFAULT_TIPS_MODE = "concise"


def source_settings(data, options=None):
    """Resolve options over original data, including legacy configurations."""
    options = options or {}
    source = options.get(CONF_SOURCE, data.get(CONF_SOURCE, DEFAULT_SOURCE))
    mode = options.get(CONF_TIPS_MODE, data.get(CONF_TIPS_MODE, DEFAULT_TIPS_MODE))
    if source not in SOURCES or mode not in TIPS_MODES:
        raise ValueError("Invalid OilPrice source or tips mode")
    return source, mode


FUEL_NAMES = {
    "92": "92号汽油",
    "95": "95号汽油",
    "98": "98号汽油",
    "0": "0号柴油",
}
