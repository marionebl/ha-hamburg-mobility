"""JSON endpoint for the map panel."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import voluptuous as vol
from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.http import KEY_HASS

from .const import CONF_GOOGLE_MAPS_API_KEY, DOMAIN
from .data import party_members, settings
from .services import FEEDBACK_SCHEMA, add_feedback


class HamburgMobilityMapView(HomeAssistantView):
    url = "/api/hamburg_mobility/map"
    name = "api:hamburg_mobility:map"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        hass = request.app[KEY_HASS]
        body: dict[str, Any] = {
            "cambio": [], "getaround": [], "stadtrad": {"stations": [], "vehicles": []},
            "plan": None, "feedback": [], "errors": {}, "party_members": [], "map_provider": "osm", "generated_at": datetime.now(timezone.utc).isoformat(),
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
            body["party_members"] = [{"name": n, "kind": k} for n, k in party_members(entries[0])]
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
