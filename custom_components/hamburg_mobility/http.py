"""JSON endpoint for the map panel."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import aiohttp
import voluptuous as vol
from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.http import KEY_HASS

import time

from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import CONF_GOOGLE_MAPS_API_KEY, DOMAIN
from .core import GoogleClient, GoogleError, TransitousClient, TransitousError
from .data import entry_contact, google_server_key, home_location, party_roster, party_rules, settings
from .services import FEEDBACK_SCHEMA, add_feedback


class HamburgMobilityMapView(HomeAssistantView):
    url = "/api/hamburg_mobility/map"
    name = "api:hamburg_mobility:map"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        hass = request.app[KEY_HASS]
        body: dict[str, Any] = {
            "cambio": [], "getaround": [], "stadtrad": {"stations": [], "vehicles": []},
            "plan": None, "feedback": [], "errors": {}, "party_members": [], "party_rules": [], "map_provider": "osm", "generated_at": datetime.now(timezone.utc).isoformat(),
        }
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        if entries:
            d = entries[0].runtime_data
            # Browser-side key, only for authenticated users (who can read the options anyway).
            if key := (settings(entries[0]).get(CONF_GOOGLE_MAPS_API_KEY) or "").strip():
                body["map_provider"], body["google_maps_api_key"] = "google", key
            body["cambio"], body["getaround"] = d.cambio.data, d.getaround.data
            body["errors"] = {"cambio": d.cambio.error, "getaround": d.getaround.error}
            if d.stadtrad:
                body["stadtrad"] = d.stadtrad.data
                body["errors"]["stadtrad"] = d.stadtrad.error
            body["party_members"] = party_roster(entries[0])
            body["party_rules"] = party_rules(entries[0])
            body["plan"] = d.last_plan
            body["feedback"] = d.feedback.for_plan(d.last_plan) if d.last_plan else []
        return self.json(body)


class HamburgMobilityFeedbackView(HomeAssistantView):
    url = "/api/hamburg_mobility/feedback"
    name = "api:hamburg_mobility:feedback"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        try:
            data = FEEDBACK_SCHEMA(await request.json())
            record = await add_feedback(request.app[KEY_HASS], data["option_id"], data["comment"], data["verdict"])
        except (ValueError, vol.Invalid, ServiceValidationError) as err:
            return self.json_message(str(err), 400)
        return self.json(record)


SUGGEST_MIN_CHARS = 3
SUGGEST_TTL_S = 600
SUGGEST_MAX_CACHE = 300
_SUGGEST_CACHE: dict[tuple[str, bool], tuple[float, list[dict[str, Any]]]] = {}


class HamburgMobilitySuggestView(HomeAssistantView):
    """Typeahead for the trip form: Google Places autocomplete with the server key, else the Transitous geocoder."""

    url = "/api/hamburg_mobility/suggest"
    name = "api:hamburg_mobility:suggest"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        hass = request.app[KEY_HASS]
        q = request.query.get("q", "").strip()
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        if len(q) < SUGGEST_MIN_CHARS or not entries:
            return self.json([])
        entry = entries[0]
        key = google_server_key(entry)
        cache_key = (q.lower(), key is not None)
        hit = _SUGGEST_CACHE.get(cache_key)
        if hit and time.monotonic() - hit[0] < SUGGEST_TTL_S:
            return self.json(hit[1])
        session = async_get_clientsession(hass)
        items: list[dict[str, Any]] | None = None
        if key:
            try:
                items = await GoogleClient(session, key).autocomplete(q, (request.query.get("session") or "")[:100] or None,
                                                                       home_location(hass))
            except GoogleError:
                items = None  # fall back below; a failure is not cached
        cacheable = items is not None
        if items is None:
            try:
                places = await TransitousClient(session, entry_contact(entry)).geocode(q, 5)
            except (TransitousError, aiohttp.ClientError, TimeoutError):
                return self.json([])
            items = [{"label": p.name, "secondary": "", "value": f"{p.lat:.5f},{p.lon:.5f}"} for p in places[:5]]
            cacheable = key is None
        if cacheable:
            if len(_SUGGEST_CACHE) >= SUGGEST_MAX_CACHE:
                _SUGGEST_CACHE.pop(next(iter(_SUGGEST_CACHE)))
            _SUGGEST_CACHE[cache_key] = (time.monotonic(), items)
        return self.json(items)


class HamburgMobilityPlaceView(HomeAssistantView):
    """Name of a Google place id (a clicked base-map POI), through the cached Place Details call the planner reuses."""

    url = "/api/hamburg_mobility/place"
    name = "api:hamburg_mobility:place"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        hass = request.app[KEY_HASS]
        place_id = request.query.get("id", "").strip()
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        key = google_server_key(entries[0]) if entries else None
        if not key:
            return self.json_message("No Google server key is set", 404)
        try:
            place = await GoogleClient(async_get_clientsession(hass), key).place_details(place_id)
        except GoogleError as err:
            return self.json_message(str(err), 400 if "Invalid" in str(err) else 502)
        if place is None:
            return self.json_message("Unknown place", 404)
        return self.json({"label": place.name, "types": GoogleClient.types_for(place_id)})
