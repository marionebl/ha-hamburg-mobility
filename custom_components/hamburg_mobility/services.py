"""Services that return response data (read by Claude through an MCP server)."""
from __future__ import annotations

import copy
from datetime import datetime, timedelta
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.components.recorder import get_instance
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .const import CONF_CAMBIO_PIN, DOMAIN, EVENT_PLAN_UPDATED, KINDS, PANEL_PATH
from .core import (
    PROFILES, CambioAccount, CambioAuthError, CambioError, TransitousClient, TransitousError, VehicleClass,
    EDIT_MODES, GoogleClient, GoogleError, Place, edit_legs, estimate_drive, is_bike_restricted, pick_class, plan_trip_result, profile_for, reset_legs,
)
from .core.gbfs import GbfsStation
from .core.track import Fix, analyze as analyze_track
from .core.geo import compact_geometry, encode_polyline, haversine_m
from .core.rules import BERLIN
from .saved_plans import DRAFT, PLANNED, strip_geometry, summary
from .core.models import Place
from .data import HmData, bike_battery, home_location, entry_contact, google_server_key, party_members, resolve_place, resolve_stop, settings

_NETWORK_ERRORS = (TransitousError, aiohttp.ClientError, TimeoutError)

PLAN_SCHEMA = vol.Schema({
    vol.Optional("origin"): cv.string,
    vol.Required("destination"): cv.string,
    vol.Optional("when"): cv.datetime,
    vol.Optional("arrive_by", default=False): cv.boolean,
    vol.Optional("profile", default="alone"): vol.In(list(PROFILES)),
    vol.Optional("party"): vol.All(cv.ensure_list, [cv.string]),
    vol.Optional("include_geometry", default=False): vol.Any("polyline", cv.boolean),
    vol.Optional("return_at"): cv.datetime,
    vol.Optional("return_leave_at"): cv.datetime,
    vol.Optional("via"): vol.All(cv.ensure_list, [cv.string], vol.Length(max=2)),
    vol.Optional("exclude"): vol.All(cv.ensure_list, [cv.string]),
    vol.Optional("stay_min"): vol.All(cv.ensure_list, [vol.All(vol.Coerce(int), vol.Range(min=0, max=1440))],
                                      vol.Length(max=2)),
    vol.Optional("draft_id"): cv.string,
})
SHARING_SCHEMA = vol.Schema({
    vol.Optional("location"): cv.string,
    vol.Optional("radius_m", default=1000): vol.All(vol.Coerce(int), vol.Range(min=50, max=20000)),
    vol.Optional("kinds", default=list(KINDS)): vol.All(cv.ensure_list, [vol.In(KINDS)]),
})
TRACK_SCHEMA = vol.Schema({
    vol.Required("entity_id"): cv.entity_id,
    vol.Optional("since"): cv.datetime,
    vol.Optional("until"): cv.datetime,
})
DEPARTURES_SCHEMA = vol.Schema({
    vol.Required("stop"): cv.string,
    vol.Optional("count", default=5): vol.All(vol.Coerce(int), vol.Range(min=1, max=20)),
})
BIKE_RULES_SCHEMA = vol.Schema({vol.Optional("when"): cv.datetime})
FEEDBACK_SCHEMA = vol.Schema({
    vol.Required("option_id"): cv.string,
    vol.Required("comment"): vol.All(cv.string, vol.Length(min=1, max=2000)),
    vol.Optional("verdict", default="reject"): vol.In(["reject", "like"]),
})
FEEDBACK_LIST_SCHEMA = vol.Schema({
    vol.Optional("limit", default=50): vol.All(vol.Coerce(int), vol.Range(min=1, max=500)),
    vol.Optional("strategy"): cv.string,
})
CAMBIO_AVAILABILITY_SCHEMA = vol.Schema({
    vol.Exclusive("station_id", "where"): cv.string,
    vol.Exclusive("location", "where"): cv.string,
    vol.Exclusive("vehicle_class", "class"): cv.string,
    vol.Exclusive("profile", "class"): vol.In(list(PROFILES)),
    vol.Required("begin"): cv.datetime,
    vol.Required("end"): cv.datetime,
    vol.Optional("max_deviation_minutes", default=30): vol.All(vol.Coerce(int), vol.Range(min=0, max=240)),
    vol.Optional("limit", default=10): vol.All(vol.Coerce(int), vol.Range(min=1, max=50)),
})
EDIT_LEGS_SCHEMA = vol.Schema({
    vol.Required("option_id"): cv.string,
    vol.Required("first_leg"): vol.All(vol.Coerce(int), vol.Range(min=0)),
    vol.Required("last_leg"): vol.All(vol.Coerce(int), vol.Range(min=0)),
    vol.Required("action"): vol.In(["replace", "remove"]),
    vol.Optional("mode"): vol.In(list(EDIT_MODES)),
    vol.Optional("label"): vol.All(cv.string, vol.Length(max=60)),
    vol.Optional("duration_min"): vol.All(vol.Coerce(int), vol.Range(min=1, max=1440)),
})
RESET_LEGS_SCHEMA = vol.Schema({vol.Required("option_id"): cv.string})
PLAN_SAVE_SCHEMA = vol.Schema({
    vol.Optional("name"): vol.All(cv.string, vol.Length(min=1, max=80)),
    vol.Required("option_id"): cv.string,
    vol.Optional("id"): cv.string,
    vol.Optional("draft_id"): cv.string,  # the draft the caller is looking at; it is the one that gets promoted
})
PLANS_SAVED_SCHEMA = vol.Schema({
    vol.Optional("limit", default=20): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
    vol.Optional("status"): vol.In([DRAFT, PLANNED]),
})
PLAN_DISCARD_SCHEMA = vol.All(vol.Schema({vol.Optional("id"): cv.string, vol.Optional("draft_id"): cv.string}),
                              cv.has_at_least_one_key("id", "draft_id"))
PLAN_ID_SCHEMA = vol.Schema({vol.Required("id"): cv.string})
CAMBIO_BOOK_SCHEMA = vol.Schema({
    vol.Required("proposal_id"): cv.string,
    vol.Required("confirm"): cv.boolean,
    vol.Optional("projected_range"): vol.All(vol.Coerce(int), vol.Range(min=1, max=2000)),
})
CAMBIO_CANCEL_SCHEMA = vol.Schema({vol.Required("booking_id"): cv.string, vol.Required("confirm"): cv.boolean})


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


def _coords(hass: HomeAssistant, value: str | None) -> tuple[float, float]:
    """A location for the station and sharing services: coordinates only, not free text."""
    loc = _place(hass, value)
    if isinstance(loc, str):
        raise ServiceValidationError("location must be 'lat,lon' or an entity with coordinates")
    return (loc.lat, loc.lon) if isinstance(loc, Place) else loc


def _strip_geometry(options: list[dict[str, Any]]) -> None:
    for opt in options:
        for leg in opt["legs"]:
            leg.pop("geometry", None)


def _encode_geometry(options: list[dict[str, Any]]) -> None:
    """Per leg: geometry -> polyline. Compact so chat does not pay tokens for duplicate points."""
    for opt in options:
        for leg in opt["legs"]:
            pts = leg.pop("geometry", None)
            if pts:
                leg["polyline"] = encode_polyline(compact_geometry(pts))


def _party_profile(entry, names: list[str]):
    """Profile of the named members from the options; `names` are matched ignoring case."""
    members = {n.lower(): (n, k) for n, k in party_members(entry)}
    if not members:
        raise ServiceValidationError("No party_members are configured in the integration options")
    chosen = []
    for name in names:
        if name.lower() not in members:
            raise ServiceValidationError(f"Unknown party member '{name}'. Valid names: {', '.join(n for n, _ in members.values())}")
        if members[name.lower()] not in chosen:
            chosen.append(members[name.lower()])
    kinds = [k for _, k in chosen]
    try:
        profile = profile_for(kinds.count("adult"), kinds.count("booster"), kinds.count("seat"))
    except ValueError as err:
        raise ServiceValidationError(str(err)) from err
    return profile, [n for n, _ in chosen]


async def _plan_trip(call: ServiceCall) -> ServiceResponse:
    hass, d = call.hass, _data(call.hass)
    p = call.data
    when = _berlin(p.get("when"))
    entry = hass.config_entries.async_loaded_entries(DOMAIN)[0]
    return_at = _berlin(p["return_at"]) if p.get("return_at") else None
    profile, party = (_party_profile(entry, p["party"]) if "party" in p else (PROFILES[p["profile"]], None))
    try:
        result = await plan_trip_result(
            async_get_clientsession(hass), _place(hass, p.get("origin")), _place(hass, p["destination"]),
            when, p["arrive_by"], profile, entry_contact(entry), return_at, d.cambio_account,
            google_server_key(entry),
            return_leave_at=_berlin(p["return_leave_at"]) if p.get("return_leave_at") else None,
            via=[_place(hass, v) for v in p.get("via", [])], stay_min=p.get("stay_min"),
            exclude=p.get("exclude"), bike_battery=await bike_battery(hass, entry),
            stadtrad=[GbfsStation(**s) for s in d.stadtrad.data["stations"]] if d.stadtrad else None)
    except ValueError as err:  # place not found
        raise ServiceValidationError(str(err)) from err
    except _NETWORK_ERRORS as err:
        raise HomeAssistantError(f"Trip planning failed: {err}") from err

    full = result.to_dict()
    d.last_plan = {**full, "profile": profile.name, "party": party, "when": when.isoformat(),
                   "arrive_by": p["arrive_by"], "planned_at": dt_util.utcnow().isoformat()}
    draft = await d.saved_plans.async_draft(d.last_plan, p.get("draft_id"))  # every plan is kept as a draft
    d.last_plan["draft_id"] = draft["id"]
    hass.bus.async_fire(EVENT_PLAN_UPDATED, {"options": len(full["options"])})

    options = [o.to_dict() for o in result.options]
    if p["include_geometry"] == "polyline":
        _encode_geometry(options)
    elif not p["include_geometry"]:
        _strip_geometry(options)
    restricted, reason = is_bike_restricted(when)
    return {
        "origin": full["origin"], "destination": full["destination"], "notes": full["notes"],
        "options": options, "draft_id": draft["id"],
        "cambio_return_at": full["cambio_return_at"],
        "party": party,
        "past_feedback": d.feedback.past_for(d.last_plan),
        "bike_rule": {"restricted": restricted, "reason": reason, "at": when.isoformat()},
        "map_path": f"/{PANEL_PATH}",
    }


async def add_feedback(hass: HomeAssistant, option_id: str, comment: str, verdict: str) -> dict[str, Any]:
    """Shared by the service and the HTTP endpoint."""
    d = _data(hass)
    plan = d.last_plan
    option = next((o for o in plan["options"] if o["id"] == option_id), None) if plan else None
    if option is None:
        known = ", ".join(o["id"] for o in plan["options"]) if plan else "none, plan a trip first"
        raise ServiceValidationError(f"Unknown option_id {option_id!r} in the last plan (known: {known})")
    return await d.feedback.async_add(plan, option, comment.strip(), verdict)


def _plan_option(hass: HomeAssistant, option_id: str) -> tuple[HmData, dict[str, Any]]:
    d = _data(hass)
    plan = d.last_plan
    option = next((o for o in plan["options"] if o["id"] == option_id), None) if plan else None
    if option is None:
        known = ", ".join(o["id"] for o in plan["options"]) if plan else "none, plan a trip first"
        raise ServiceValidationError(f"Unknown option_id {option_id!r} in the last plan (known: {known})")
    return d, option


def _edited_response(hass: HomeAssistant, d: HmData, option: dict[str, Any]) -> dict[str, Any]:
    hass.bus.async_fire(EVENT_PLAN_UPDATED, {"options": len(d.last_plan["options"])})
    out = {**option, "legs": [{k: v for k, v in l.items() if k != "geometry"} for l in option["legs"]]}
    out.pop("original_legs", None)
    return {"option": out}


async def _sync_draft(d: HmData) -> None:
    """Leg edits of an open draft are part of the draft."""
    plan = d.last_plan
    if plan and plan.get("draft_id"):
        await d.saved_plans.async_draft(plan, plan["draft_id"])


async def _car_route(hass: HomeAssistant, first: dict[str, Any], last: dict[str, Any]) -> dict[str, Any]:
    """The drive for a car leg that replaces first..last: Google Routes (traffic-aware at the span's start) with a server key,
    else the straight-line estimate. A failing Google call falls back too."""
    a, b = first["from_place"], last["to_place"]
    entry = hass.config_entries.async_loaded_entries(DOMAIN)[0]
    key = google_server_key(entry)
    if key:
        try:
            r = await GoogleClient(async_get_clientsession(hass), key).drive(
                Place(a["name"], a["lat"], a["lon"]), Place(b["name"], b["lat"], b["lon"]), datetime.fromisoformat(first["start"]))
        except (GoogleError, *_NETWORK_ERRORS):
            r = None
        if r is not None:
            return {"duration_s": r.duration_s, "distance_m": r.distance_m, "geometry": r.geometry}
    return estimate_drive(a, b)


async def _edit_legs(call: ServiceCall) -> ServiceResponse:
    p = call.data
    d, option = _plan_option(call.hass, p["option_id"])
    route = None
    legs = option["legs"]
    if (p["action"] == "replace" and p.get("mode") == "car" and not p.get("duration_min")
            and 0 <= p["first_leg"] <= p["last_leg"] < len(legs)):
        route = await _car_route(call.hass, legs[p["first_leg"]], legs[p["last_leg"]])
    try:
        edit_legs(option, p["first_leg"], p["last_leg"], p["action"], p.get("mode"), p.get("label"), p.get("duration_min"), route)
    except ValueError as err:
        raise ServiceValidationError(str(err)) from err
    await _sync_draft(d)
    return _edited_response(call.hass, d, option)


async def _reset_legs(call: ServiceCall) -> ServiceResponse:
    d, option = _plan_option(call.hass, call.data["option_id"])
    reset_legs(option)
    await _sync_draft(d)
    return _edited_response(call.hass, d, option)


async def _promote_draft(d: HmData, record: dict[str, Any], draft_id: str | None = None) -> None:
    """A trip saved from a draft replaces that draft. A named draft_id is the only one removed (a newer plan from chat must not
    cost another route its draft); without one it is the last plan's own draft, which is what was saved."""
    plan = d.last_plan
    if draft_id:
        if d.saved_plans.get(draft_id) is not None:
            await d.saved_plans.async_delete(draft_id)
        if plan and plan.get("draft_id") == draft_id:
            plan.pop("draft_id", None)
        return
    draft_id = plan.get("draft_id") if plan else None
    if draft_id and d.saved_plans.get(draft_id) is not None:
        await d.saved_plans.async_delete(draft_id)
    if plan and draft_id:
        plan.pop("draft_id", None)  # (saving does not turn the fresh plan into an opened one, so no saved_id)


async def _plan_save(call: ServiceCall) -> ServiceResponse:
    p = call.data
    d = _data(call.hass)
    draft = d.saved_plans.get(p["draft_id"]) if p.get("draft_id") else None
    # The panel names the draft it shows; chat may have replaced last_plan since.
    plan = draft["plan"] if draft and draft["status"] == DRAFT else d.last_plan
    if plan is None:
        raise ServiceValidationError("No plan to save, plan a trip first")
    option_id = p["option_id"]
    if not any(o["id"] == option_id for o in plan["options"]):
        known = ", ".join(o["id"] for o in plan["options"])
        raise ServiceValidationError(f"Unknown option_id {option_id!r} (known: {known})")
    try:
        record = await d.saved_plans.async_save(plan, p.get("name"), option_id, p.get("id"))
    except KeyError as err:
        raise ServiceValidationError(f"Unknown saved plan id {p['id']!r}") from err
    await _promote_draft(d, record, p.get("draft_id"))
    return summary(record)


async def _plans_saved(call: ServiceCall) -> ServiceResponse:
    return {"plans": _data(call.hass).saved_plans.newest_first(call.data["limit"], call.data.get("status"))}


async def _plan_open(call: ServiceCall) -> ServiceResponse:
    d = _data(call.hass)
    record = d.saved_plans.get(call.data["id"])
    if record is None:
        raise ServiceValidationError(f"Unknown saved plan id {call.data['id']!r}")
    if record["status"] == DRAFT:  # a draft opens with all its options
        d.last_plan = {**copy.deepcopy(record["plan"]), "draft_id": record["id"]}
    else:
        d.last_plan = {**copy.deepcopy(record["plan"]), "saved_id": record["id"], "selected_option_id": record["selected_option_id"]}
    call.hass.bus.async_fire(EVENT_PLAN_UPDATED, {"options": len(d.last_plan["options"])})
    return {"id": record["id"], "name": record["name"], "status": record["status"], "selected_option_id": record["selected_option_id"],
            "plan": strip_geometry(d.last_plan)}


async def _plan_delete(call: ServiceCall) -> ServiceResponse:
    try:
        await _data(call.hass).saved_plans.async_delete(call.data["id"])
    except KeyError as err:
        raise ServiceValidationError(f"Unknown saved plan id {call.data['id']!r}") from err
    return {"deleted": call.data["id"]}


async def _plan_discard(call: ServiceCall) -> ServiceResponse:
    """Delete a draft or a planned trip; if it is the open plan the map is emptied."""
    d = _data(call.hass)
    rid = call.data.get("id") or call.data["draft_id"]
    record = d.saved_plans.get(rid)
    if record is None:
        raise ServiceValidationError(f"Unknown route id {rid!r}")
    await d.saved_plans.async_delete(rid)
    plan = d.last_plan
    if plan and rid in (plan.get("draft_id"), plan.get("saved_id")):
        d.last_plan = None
        call.hass.bus.async_fire(EVENT_PLAN_UPDATED, {"options": 0})
    return {"discarded": rid, "status": record["status"]}


async def _trip_feedback(call: ServiceCall) -> ServiceResponse:
    p = call.data
    return await add_feedback(call.hass, p["option_id"], p["comment"], p["verdict"])


async def _feedback_list(call: ServiceCall) -> ServiceResponse:
    p = call.data
    return {"feedback": _data(call.hass).feedback.newest_first(p.get("strategy"), p["limit"])}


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
                count=s["vehicle_count"], live=False, station_id=s["id"])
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
    loc = _coords(call.hass, p.get("location"))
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


def _read_fixes(hass: HomeAssistant, entity_id: str, since: datetime, until: datetime) -> list[Fix]:
    """Every location report of a tracker in the window, from the recorder (runs in the executor)."""
    from homeassistant.components.recorder import history

    states = history.get_significant_states(
        hass, since, until, [entity_id], None, True, False, False, False).get(entity_id, [])
    fixes = []
    for st in states:
        a = st.attributes
        if a.get("latitude") is None or a.get("longitude") is None:
            continue
        fixes.append(Fix(st.last_updated, float(a["latitude"]), float(a["longitude"]),
                         a.get("speed") if isinstance(a.get("speed"), (int, float)) and a["speed"] >= 0 else None,
                         a.get("gps_accuracy"), st.state))
    return fixes


async def _track_trip(call: ServiceCall) -> ServiceResponse:
    """How a tracked person travels right now: vehicle, journey phase and arrival at home."""
    d = _data(call.hass)
    entry = call.hass.config_entries.async_loaded_entries(DOMAIN)[0]
    client = TransitousClient(async_get_clientsession(call.hass), entry_contact(entry))
    until = _berlin(call.data.get("until")) if call.data.get("until") else dt_util.utcnow()
    since = _berlin(call.data["since"]) if call.data.get("since") else until - timedelta(hours=36)
    entity = call.data["entity_id"]
    if call.hass.states.get(entity) is None:
        raise ServiceValidationError(f"{entity} does not exist")
    fixes = await get_instance(call.hass).async_add_executor_job(_read_fixes, call.hass, entity, since, until)
    last_home = max((i for i, f in enumerate(fixes) if f.state == "home"), default=None)
    outing = fixes[last_home:] if last_home is not None else fixes  # the walk from home starts the trip
    now_ts = until.timestamp()
    for key in [k for k in d.track_cache if k[2] * 600 > now_ts - 2400 or k[2] * 600 < now_ts - 40 * 3600]:
        del d.track_cache[key]  # recent timetable windows change with real-time data, old ones are not needed
    home = home_location(call.hass)
    zone = call.hass.states.get("zone.home")
    try:
        result = await analyze_track(outing, home, zone.name if zone else "Home", until, client, d.track_cache)
    except _NETWORK_ERRORS as err:
        raise HomeAssistantError(f"Trip tracking failed: {err}") from err
    result["fixes_used"] = len(outing)
    return result


async def _bike_rules(call: ServiceCall) -> ServiceResponse:
    when = _berlin(call.data.get("when"))
    restricted, reason = is_bike_restricted(when)
    return {"restricted": restricted, "reason": reason, "at": when.isoformat()}


def _account(hass: HomeAssistant) -> CambioAccount:
    account = _data(hass).cambio_account
    if account is None:
        raise ServiceValidationError(
            "No Cambio account is configured. Add the Cambio username and password in the "
            "integration options (Settings > Devices & services > Hamburg Mobility > Configure).")
    return account


def _require_confirm(call: ServiceCall, what: str) -> None:
    if call.data["confirm"] is not True:
        raise ServiceValidationError(
            f"Not executed: {what}. Ask the user to agree to exactly this, then call again with confirm: true.")


def _require_pin(hass: HomeAssistant) -> None:
    entry = hass.config_entries.async_loaded_entries(DOMAIN)[0]
    if not settings(entry).get(CONF_CAMBIO_PIN):
        raise ServiceValidationError(
            "No Cambio PIN is configured. Cambio asks for the 4-digit PIN to confirm or cancel a booking; "
            "add it in the integration options.")


async def _cambio_call(coro):
    try:
        return await coro
    except CambioAuthError as err:
        raise HomeAssistantError(
            f"Cambio login failed, check the credentials in the integration options ({err})") from err
    except (CambioError, *_NETWORK_ERRORS) as err:
        raise HomeAssistantError(f"Cambio request failed: {err}") from err


def _resolve_class(d: HmData, call: ServiceCall, station_id: str | None) -> str:
    """vehicle_class (id or name), or the class that fits `profile` (at that station, or anywhere)."""
    stations = [s for s in d.cambio.data if station_id is None or s["id"] == station_id]
    if not stations:
        raise ServiceValidationError(
            "Unknown Cambio station id" if station_id else "Cambio station data is not loaded yet, try again")
    classes = {c["id"]: c for s in stations for c in s["classes"] if c.get("id")}
    p = call.data
    if p.get("vehicle_class"):
        wanted = p["vehicle_class"].strip().lower()
        for c in classes.values():
            if wanted in (c["id"].lower(), c["name"].lower()):
                return c["id"]
        raise ServiceValidationError(
            f"Unknown vehicle class {p['vehicle_class']!r}. Known: " + ", ".join(
                f"{c['name']} ({c['id']})" for c in classes.values()))
    if not p.get("profile"):
        raise ServiceValidationError("Give vehicle_class or profile")
    pick = pick_class([VehicleClass(**c) for c in classes.values()], PROFILES[p["profile"]])
    if not pick:
        raise ServiceValidationError(f"No Cambio class has {PROFILES[p['profile']].party_size} seats")
    return pick[0].id


async def _cambio_availability(call: ServiceCall) -> ServiceResponse:
    d, p = _data(call.hass), call.data
    account = _account(call.hass)
    begin, end = _berlin(p["begin"]), _berlin(p["end"])
    if end <= begin:
        raise ServiceValidationError("end must be after begin")
    station_id = p.get("station_id")
    where = None
    if station_id is None:
        loc = _coords(call.hass, p.get("location"))
        where = {"lat": loc[0], "lon": loc[1]}
    class_id = _resolve_class(d, call, station_id)
    deviation = f"PT{p['max_deviation_minutes']}M"
    proposals = await _cambio_call(account.check_availability(
        class_id, begin, end, station_id=station_id, center=(loc[0], loc[1]) if where else None,
        max_deviation=deviation))
    items = [x.to_dict() for x in proposals]
    if where:  # Cambio proposes stations across the city; nearest first keeps the answer readable
        for item in items:
            item["distance_m"] = round(haversine_m(where["lat"], where["lon"], item["lat"], item["lon"]))
        items.sort(key=lambda i: i["distance_m"])
    return {
        "query": {"station_id": station_id, "location": where, "vehicle_class_id": class_id,
                  "begin": begin.isoformat(), "end": end.isoformat(), "max_deviation": deviation},
        "total_proposals": len(items),
        "proposals": items[:p["limit"]],
        "note": "Proposals book nothing. Booking costs money: show the user the exact proposal and call "
                "cambio_book only after they agreed to it.",
    }


async def _book_promotes_draft(hass: HomeAssistant, proposal_id: str) -> None:
    """A booked car-share option turns its draft into a planned trip for that option."""
    d = _data(hass)
    pool = [d.last_plan] if d.last_plan and d.last_plan.get("draft_id") else []
    pool += [r["plan"] | {"draft_id": r["id"]} for r in reversed(d.saved_plans.records) if r["status"] == DRAFT]
    for plan in pool:
        opt = next((o for o in plan["options"] if (o.get("availability") or {}).get("proposal_id") == proposal_id), None)
        if opt is None:
            continue
        live = d.last_plan if d.last_plan and d.last_plan.get("draft_id") == plan["draft_id"] else None
        source = live or d.saved_plans.get(plan["draft_id"])["plan"] | {"draft_id": plan["draft_id"]}
        await d.saved_plans.async_save(source, None, opt["id"])
        await d.saved_plans.async_delete(plan["draft_id"])
        if live:
            live.pop("draft_id", None)
        hass.bus.async_fire(EVENT_PLAN_UPDATED, {"options": len(d.last_plan["options"]) if d.last_plan else 0})
        return


async def _cambio_book(call: ServiceCall) -> ServiceResponse:
    # Checks first, no network before all of them pass.
    _require_confirm(call, "cambio_book creates a Cambio booking that costs money")
    account = _account(call.hass)
    _require_pin(call.hass)
    booking = await _cambio_call(account.book(call.data["proposal_id"], call.data.get("projected_range")))
    await _book_promotes_draft(call.hass, call.data["proposal_id"])
    return {"booked": True, "booking": booking}


async def _cambio_bookings(call: ServiceCall) -> ServiceResponse:
    return {"bookings": await _cambio_call(_account(call.hass).bookings())}


async def _cambio_cancel(call: ServiceCall) -> ServiceResponse:
    _require_confirm(call, "cambio_cancel cancels a Cambio booking (cancellation fees can apply)")
    account = _account(call.hass)
    _require_pin(call.hass)
    return await _cambio_call(account.cancel(call.data["booking_id"]))


def async_register_services(hass: HomeAssistant) -> None:
    for name, handler, schema in (
        ("plan_trip", _plan_trip, PLAN_SCHEMA),
        ("sharing_nearby", _sharing_nearby, SHARING_SCHEMA),
        ("departures", _departures, DEPARTURES_SCHEMA),
        ("track_trip", _track_trip, TRACK_SCHEMA),
        ("bike_rules", _bike_rules, BIKE_RULES_SCHEMA),
        ("cambio_availability", _cambio_availability, CAMBIO_AVAILABILITY_SCHEMA),
        ("cambio_book", _cambio_book, CAMBIO_BOOK_SCHEMA),
        ("cambio_bookings", _cambio_bookings, vol.Schema({})),
        ("cambio_cancel", _cambio_cancel, CAMBIO_CANCEL_SCHEMA),
        ("edit_legs", _edit_legs, EDIT_LEGS_SCHEMA),
        ("reset_legs", _reset_legs, RESET_LEGS_SCHEMA),
        ("plan_save", _plan_save, PLAN_SAVE_SCHEMA),
        ("plans_saved", _plans_saved, PLANS_SAVED_SCHEMA),
        ("plan_open", _plan_open, PLAN_ID_SCHEMA),
        ("plan_delete", _plan_delete, PLAN_ID_SCHEMA),
        ("plan_discard", _plan_discard, PLAN_DISCARD_SCHEMA),
        ("feedback_list", _feedback_list, FEEDBACK_LIST_SCHEMA),
    ):
        hass.services.async_register(DOMAIN, name, handler, schema=schema,
                                     supports_response=SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, "trip_feedback", _trip_feedback, schema=FEEDBACK_SCHEMA,
                                 supports_response=SupportsResponse.OPTIONAL)
