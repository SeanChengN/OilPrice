"""Config flow for OilPrice integration."""
import logging
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import selector
from . import DOMAIN
from .const import CONF_SOURCE, CONF_TIPS_MODE, DEFAULT_SOURCE, DEFAULT_TIPS_MODE, SOURCES, TIPS_MODES, source_settings

_LOGGER = logging.getLogger(__name__)


def settings_schema(source=DEFAULT_SOURCE, tips_mode=DEFAULT_TIPS_MODE):
    """Use translated fixed choices for both setup and options."""
    return {
        vol.Required(CONF_SOURCE, default=source): selector.SelectSelector(
            selector.SelectSelectorConfig(options=list(SOURCES), translation_key="source")
        ),
        vol.Required(CONF_TIPS_MODE, default=tips_mode): selector.SelectSelector(
            selector.SelectSelectorConfig(options=list(TIPS_MODES), translation_key="tips_mode")
        ),
    }

class OilPriceConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for OilPrice."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return OilPriceOptionsFlow()

    async def async_step_user(self, user_input=None):
        """Handle the initial step."""
        errors = {}
        
        if user_input is not None:
            try:
                source, tips_mode = source_settings(user_input)
            except ValueError:
                errors["base"] = "invalid_settings"
            else:
                user_input = {**user_input, CONF_SOURCE: source, CONF_TIPS_MODE: tips_mode}
        if user_input is not None and not errors:
            # 检查是否已经存在相同名称的配置
            await self.async_set_unique_id(user_input["name"])
            self._abort_if_unique_id_configured()
            
            # 创建配置条目
            return self.async_create_entry(
                title=user_input["name"],
                data=user_input
            )

        data_schema = vol.Schema({
            vol.Required("name", default="油价"): str,
            vol.Required("region", default="zhejiang"): str,
            **settings_schema(),
        })

        return self.async_show_form(
            step_id="user", 
            data_schema=data_schema, 
            errors=errors
        )
    
    async def async_step_import(self, import_config):
        """Handle import from YAML."""
        # 检查是否已经存在相同名称的配置
        await self.async_set_unique_id(import_config.get("name", "油价"))
        self._abort_if_unique_id_configured()
        
        return self.async_create_entry(
            title=import_config.get("name", "油价"),
            data=import_config
        )


class OilPriceOptionsFlow(config_entries.OptionsFlow):
    """Change presentation/source without changing the entry's identity."""

    async def async_step_init(self, user_input=None):
        errors = {}
        options = {**self.config_entry.options, **(user_input or {})}
        try:
            source, tips_mode = source_settings(self.config_entry.data, options)
        except ValueError:
            errors["base"] = "invalid_settings"
            source, tips_mode = source_settings(self.config_entry.data, self.config_entry.options)
        if user_input is not None and not errors:
            return self.async_create_entry(
                title="", data={**options, CONF_SOURCE: source, CONF_TIPS_MODE: tips_mode}
            )
        return self.async_show_form(
            step_id="init", data_schema=vol.Schema(settings_schema(source, tips_mode)), errors=errors
        )
