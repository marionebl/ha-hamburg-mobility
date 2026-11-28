"""Services that return response data (read by Claude through an MCP server)."""
from __future__ import annotations

from datetime import datetime
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .const import DOMAIN, EVENT_PLAN_UPDATED, KINDS, PANEL_PATH
from .core import PROFILES, TransitousClient, TransitousError, is_bike_restricted, plan_trip_result
from .core.geo import haversine_m
from .core.rules import BERLIN
from .data import HmData, entry_contact, resolve_place, resolve_stop

_NETWORK_ERRORS = (TransitousError, aiohttp.ClientError, TimeoutError)

PLAN_SCHEMA = vol.Schema({
    vol.Optional("origin"): cv.string,
    vol.Required("destination"): cv.string,
    vol.Optional("when"): cv.datetime,
    vol.Optional("arrive_by", default=False): cv.boolean,
    vol.Optional("profile", default="alone"): vol.In(list(PROFILES)),
    vol.Optional("include_geometry", default=False): cv.boolean,
})
SHARING_SCHEMA = vol.Schema({
    vol.Optional("location"): cv.string,
    vol.Optional("radius_m", default=1000): vol.All(vol.Coerce(int), vol.Range(min=50, max=20000)),
    vol.Optional("kinds", default=list(KINDS)): vol.All(cv.ensure_list, [vol.In(KINDS)]),
})
DEPARTURES_SCHEMA = vol.Schema({
    vol.Required("stop"): cv.string,
    vol.Optional("count", default=5): vol.All(vol.Coerce(int), vol.Range(min=1, max=20)),
})
BIKE_RULES_SCHEMA = vol.Schema({vol.Optional("when"): cv.datetime})


def _data(hass: HomeAssistant) -> HmData:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        raise ServiceValidationError("Hamburg Mobility is not set up. Add the integration first.")
    return entries[0].runtime_data


def _berlin(when: datetime | None) -> datetime:
    """Naive times are Europe/Berlin, as in the core."""
    if when is None:
        return datetime.now(BERLIN)
    return when.replace(tzinfo=BERLIN) if when.tzinfo is None else when


def _place(hass: HomeAssistant, value: str | None):
    try:
        return resolve_place(hass, value)
    except ValueError as err:
        raise ServiceValidationError(str(err)) from err


def _strip_geometry(options: list[dict[str, Any]]) -> None:
    for opt in options:
        for leg in opt["legs"]:
            leg.pop("geometry", None)


async def _plan_trip(call: ServiceCall) -> ServiceResponse:
    hass, d = call.hass, _data(call.hass)
    p = call.data
    when = _berlin(p.get("when"))
    entry = hass.config_entries.async_loaded_entries(DOMAIN)[0]
    try:
        result = await plan_trip_result(
            async_get_clientsession(hass), _place(hass, p.get("origin")), _place(hass, p["destination"]),
            when, p["arrive_by"], p["profile"], entry_contact(entry))
    except ValueError as err:  # place not found
        raise ServiceValidationError(str(err)) from err
    except _NETWORK_ERRORS as err:
        raise HomeAssistantError(f"Trip planning failed: {err}") from err

    full = result.to_dict()
    d.last_plan = {**full, "profile": p["profile"], "when": when.isoformat(),
                   "arrive_by": p["arrive_by"], "planned_at": dt_util.utcnow().isoformat()}
    hass.bus.async_fire(EVENT_PLAN_UPDATED, {"options": len(full["options"])})

    options = [o.to_dict() for o in result.options]
    if not p["include_geometry"]:
        _strip_geometry(options)
    restricted, reason = is_bike_restricted(when)
    return {
        "origin": full["origin"], "destination": full["destination"], "notes": full["notes"],
        "options": options,
        "bike_rule": {"restricted": restricted, "reason": reason, "at": when.isoformat()},
        "map_path": f"/{PANEL_PATH}",
    }


def _sharing_items(d: HmData, lat: float, lon: float, radius: float, kinds: list[str]):
    items: list[dict[str, Any]] = []
    errors: dict[str, str] = {}

    def add(provider, name, la, lo, **extra):
        dist = haversine_m(lat, lon, la, lo)
        if dist <= radius:
            items.append({"provider": provider, "name": name, "distance_m": round(dist),
                          "lat": la, "lon": lo, **extra})

    if "cambio" in kinds:
        for s in d.cambio.data:
            add("cambio", s["name"], s["lat"], s["lon"], classes=[c["name"] for c in s["classes"]],
                count=s["vehicle_count"], live=False)
        if d.cambio.error:
            errors["cambio"] = d.cambio.error
    if "getaround" in kinds:
        for v in d.getaround.data:
            if v["reserved"] or v["disabled"]:
                continue
            add("getaround", v["type_name"] or "Getaround car", v["lat"], v["lon"],
                classes=[v["type_name"]] if v["type_name"] else [], count=1, live=True,
                rent_url=v["rent_url"])
        if d.getaround.error:
            errors["getaround"] = d.getaround.error
    if "stadtrad" in kinds:
        if d.stadtrad is None:
            errors["stadtrad"] = "not configured (needs a DB API Marketplace key)"
        else:
            for s in d.stadtrad.data["stations"]:
                add("stadtrad", s["name"], s["lat"], s["lon"], classes=["bike"],
                    count=s["vehicles_available"], live=True)
            for v in d.stadtrad.data["vehicles"]:
                if not (v["reserved"] or v["disabled"]):
                    add("stadtrad", "StadtRAD", v["lat"], v["lon"], classes=["bike"], count=1, live=True)
            if d.stadtrad.error:
                errors["stadtrad"] = d.stadtrad.error
    items.sort(key=lambda x: x["distance_m"])
    return items, errors


async def _sharing_nearby(call: ServiceCall) -> ServiceResponse:
    d = _data(call.hass)
    p = call.data
    loc = _place(call.hass, p.get("location"))
    if isinstance(loc, str):
        raise ServiceValidationError("location must be 'lat,lon' or an entity with coordinates")
    items, errors = _sharing_items(d, loc[0], loc[1], p["radius_m"], p["kinds"])
    return {"location": {"lat": loc[0], "lon": loc[1]}, "radius_m": p["radius_m"],
            "results": items, "errors": errors}


async def _departures(call: ServiceCall) -> ServiceResponse:
    _data(call.hass)
    entry = call.hass.config_entries.async_loaded_entries(DOMAIN)[0]
    client = TransitousClient(async_get_clientsession(call.hass), entry_contact(entry))
    try:
        stop = await resolve_stop(client, call.data["stop"])
        deps = await client.stoptimes(stop["id"], call.data["count"])
    except ValueError as err:
        raise ServiceValidationError(str(err)) from err
    except _NETWORK_ERRORS as err:
        raise HomeAssistantError(f"Departure lookup failed: {err}") from err
    return {"stop": stop, "departures": [
        {"line": x.line, "headsign": x.headsign, "category": x.category,
         "planned": x.scheduled_departure.isoformat(), "departure": x.departure.isoformat(),
         "realtime": x.real_time, "track": x.track} for x in deps]}


async def _bike_rules(call: ServiceCall) -> ServiceResponse:
    when = _berlin(call.data.get("when"))
    restricted, reason = is_bike_restricted(when)
    return {"restricted": restricted, "reason": reason, "at": when.isoformat()}


def async_register_services(hass: HomeAssistant) -> None:
    for name, handler, schema in (
        ("plan_trip", _plan_trip, PLAN_SCHEMA),
        ("sharing_nearby", _sharing_nearby, SHARING_SCHEMA),
        ("departures", _departures, DEPARTURES_SCHEMA),
        ("bike_rules", _bike_rules, BIKE_RULES_SCHEMA),
    ):
        hass.services.async_register(DOMAIN, name, handler, schema=schema,
                                     supports_response=SupportsResponse.ONLY)
