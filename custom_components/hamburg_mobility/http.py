"""JSON endpoint for the map panel."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.helpers.http import KEY_HASS

from .const import DOMAIN


class HamburgMobilityMapView(HomeAssistantView):
    url = "/api/hamburg_mobility/map"
    name = "api:hamburg_mobility:map"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        hass = request.app[KEY_HASS]
        body: dict[str, Any] = {
            "cambio": [], "getaround": [], "stadtrad": {"stations": [], "vehicles": []},
            "plan": None, "errors": {}, "generated_at": datetime.now(timezone.utc).isoformat(),
        }
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        if entries:
            d = entries[0].runtime_data
            body["cambio"], body["getaround"] = d.cambio.data, d.getaround.data
            body["errors"] = {"cambio": d.cambio.error, "getaround": d.getaround.error}
            if d.stadtrad:
                body["stadtrad"] = d.stadtrad.data
                body["errors"]["stadtrad"] = d.stadtrad.error
            body["plan"] = d.last_plan
        return self.json(body)
