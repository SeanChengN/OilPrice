"""One bounded fetch per configuration, shared by all five entities."""

import logging

from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from requests import RequestException, request

from .api import parse_oilprice, region_url
from .const import DOMAIN, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)


class OilPriceDataUpdateCoordinator(DataUpdateCoordinator[dict]):
    """Fetch off the event loop and retain the last successful snapshot."""

    def __init__(self, hass, name, region, config_entry=None):
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN} {name}",
            update_interval=UPDATE_INTERVAL,
            request_refresh_debouncer=Debouncer(
                hass, _LOGGER, cooldown=1, immediate=False
            ),
        )
        self.region = region
        self.last_attempt_time = None

    def _fetch_data(self):
        response = request(
            "GET",
            region_url(self.region),
            headers={"User-Agent": "Mozilla/5.0 (compatible; OilPrice/1.1)"},
            timeout=10,
        )
        response.raise_for_status()
        return parse_oilprice(response.content)

    async def _async_update_data(self):
        try:
            state, entries = await self.hass.async_add_executor_job(self._fetch_data)
        except (RequestException, ValueError) as err:
            raise UpdateFailed(str(err)) from err
        finally:
            self.last_attempt_time = dt_util.now().strftime("%Y-%m-%d %H:%M:%S")
        return {"state": state, **entries, "update_time": self.last_attempt_time}
