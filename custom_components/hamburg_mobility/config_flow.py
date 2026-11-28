"""Config and options flow. Single instance (manifest: single_config_entry)."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.core import callback
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .const import CONF_CONTACT, CONF_STADTRAD_API_KEY, CONF_STADTRAD_CLIENT_ID, CONF_STOPS, DOMAIN

_TEXT = TextSelector()
_SECRET = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
SCHEMA = vol.Schema({
    vol.Optional(CONF_CONTACT): _TEXT,
    vol.Optional(CONF_STOPS): _TEXT,
    vol.Optional(CONF_STADTRAD_CLIENT_ID): _TEXT,
    vol.Optional(CONF_STADTRAD_API_KEY): _SECRET,
})


class HamburgMobilityConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="Hamburg Mobility", data=user_input)
        return self.async_show_form(step_id="user", data_schema=SCHEMA)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> HamburgMobilityOptionsFlow:
        return HamburgMobilityOptionsFlow()


class HamburgMobilityOptionsFlow(OptionsFlowWithReload):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        current = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(
            step_id="init", data_schema=self.add_suggested_values_to_schema(SCHEMA, current))
