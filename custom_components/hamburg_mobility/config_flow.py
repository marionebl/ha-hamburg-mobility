"""Config and options flow. Single instance (manifest: single_config_entry)."""
from __future__ import annotations

import logging
import re
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlowWithReload
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .const import (
    CONF_CAMBIO_PASSWORD, CONF_CAMBIO_PIN, CONF_CAMBIO_USERNAME, CONF_BIKE_BATTERY, CONF_BIKE_RANGE_KM, CONF_CONTACT, CONF_GOOGLE_MAPS_API_KEY,
    CONF_GOOGLE_SERVER_API_KEY, CONF_PARTY_MEMBERS, CONF_PARTY_RULES, CONF_STADTRAD_API_KEY, CONF_STADTRAD_CLIENT_ID, CONF_STOPS, DOMAIN,
)
from .core import CambioAccount, CambioAuthError, CambioError, parse_party_members, parse_party_rules

_TEXT = TextSelector()
_SECRET = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
SCHEMA = vol.Schema({
    vol.Optional(CONF_CONTACT): _TEXT,
    vol.Optional(CONF_STOPS): _TEXT,
    vol.Optional(CONF_PARTY_MEMBERS): _TEXT,
    vol.Optional(CONF_PARTY_RULES): _TEXT,
    vol.Optional(CONF_BIKE_BATTERY): _TEXT,
    vol.Optional(CONF_BIKE_RANGE_KM): vol.All(vol.Coerce(float), vol.Range(min=5, max=200)),
    vol.Optional(CONF_STADTRAD_CLIENT_ID): _TEXT,
    vol.Optional(CONF_STADTRAD_API_KEY): _SECRET,
    vol.Optional(CONF_CAMBIO_USERNAME): _TEXT,
    vol.Optional(CONF_CAMBIO_PASSWORD): _SECRET,
    vol.Optional(CONF_CAMBIO_PIN): _SECRET,
    vol.Optional(CONF_GOOGLE_MAPS_API_KEY): _SECRET,
    vol.Optional(CONF_GOOGLE_SERVER_API_KEY): _SECRET,
})
_LOGGER = logging.getLogger(__name__)
_CAMBIO_KEYS = (CONF_CAMBIO_USERNAME, CONF_CAMBIO_PASSWORD, CONF_CAMBIO_PIN)
_CLEARABLE = (*_CAMBIO_KEYS, CONF_BIKE_BATTERY, CONF_BIKE_RANGE_KM, CONF_PARTY_MEMBERS, CONF_PARTY_RULES, CONF_GOOGLE_MAPS_API_KEY, CONF_GOOGLE_SERVER_API_KEY)


async def _validate(hass: HomeAssistant, data: dict[str, Any]) -> tuple[dict[str, str], str]:
    """Check the Cambio fields. A real login proves the credentials; the PIN can only be checked by format.
    Returns the errors and Cambio's own error text, which the form shows (it has no secrets)."""
    errors: dict[str, str] = {}
    detail = ""
    names: list[str] = []
    try:
        names = [n for n, _ in parse_party_members(data.get(CONF_PARTY_MEMBERS))]
    except ValueError as err:
        errors[CONF_PARTY_MEMBERS] = str(err)
    try:
        parse_party_rules(data.get(CONF_PARTY_RULES), names)
    except ValueError as err:
        errors[CONF_PARTY_RULES] = str(err)
    user, password, pin = (data.get(k) for k in _CAMBIO_KEYS)
    if bool(user) != bool(password):
        errors["base"] = "cambio_incomplete"
    if pin and not re.fullmatch(r"\d{4}", pin):
        errors[CONF_CAMBIO_PIN] = "invalid_pin"
    if user and password and not errors:
        try:
            await CambioAccount(async_get_clientsession(hass), user, password).login()
        except CambioAuthError:
            errors["base"] = "invalid_auth"
        except CambioError as err:
            errors["base"] = "cannot_connect"
            detail = str(err)
            _LOGGER.warning("Cambio login check failed: %s", detail)
    return errors, detail


def _with_cleared_secrets(data: dict[str, Any]) -> dict[str, Any]:
    """Options override the setup data, so an emptied field must be stored as empty, not omitted."""
    return {**{k: "" for k in _CLEARABLE}, **data}


class HamburgMobilityConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        detail = ""
        if user_input is not None:
            errors, detail = await _validate(self.hass, user_input)
            if not errors:
                return self.async_create_entry(title="Hamburg Mobility", data=user_input)
        return self.async_show_form(
            step_id="user", errors=errors, description_placeholders={"error_detail": detail},
            data_schema=self.add_suggested_values_to_schema(SCHEMA, user_input or {}))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> HamburgMobilityOptionsFlow:
        return HamburgMobilityOptionsFlow()


class HamburgMobilityOptionsFlow(OptionsFlowWithReload):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        detail = ""
        if user_input is not None:
            errors, detail = await _validate(self.hass, user_input)
            if not errors:
                return self.async_create_entry(data=_with_cleared_secrets(user_input))
        current = user_input or {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(
            step_id="init", errors=errors, description_placeholders={"error_detail": detail},
            data_schema=self.add_suggested_values_to_schema(SCHEMA, current))
