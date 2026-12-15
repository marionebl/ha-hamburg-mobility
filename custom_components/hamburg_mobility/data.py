"""Runtime data and shared helpers."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.components.recorder import get_instance
from homeassistant.helpers.location import has_location
from homeassistant.util import dt as dt_util

from .core.models import BikeBattery, Place
from .const import (
    CONF_CAMBIO_PASSWORD, CONF_CAMBIO_PIN, CONF_CAMBIO_USERNAME, CONF_CONTACT, CONF_GOOGLE_SERVER_API_KEY, CONF_STADTRAD_API_KEY,
    CONF_BIKE_BATTERY, CONF_BIKE_RANGE_KM, CONF_PARTY_MEMBERS, CONF_PARTY_RULES, DEFAULT_BIKE_RANGE_KM, CONF_STADTRAD_CLIENT_ID, CONF_STOPS,
)
from .coordinator import DeparturesCoordinator, SourceCoordinator
from .core import CambioAccount, TransitousClient, parse_party, parse_party_members, parse_party_rules
from .feedback import FeedbackStore
from .saved_plans import SavedPlansStore

_LATLON = re.compile(r"^\s*(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)\s*$")
_ENTITY_ID = re.compile(r"^[a-z_]+\.[a-z0-9_]+$")


@dataclass
class HmData:
    cambio: SourceCoordinator
    getaround: SourceCoordinator
    stadtrad: SourceCoordinator | None
    departures: list[DeparturesCoordinator] = field(default_factory=list)
    cambio_account: CambioAccount | None = None  # only when username and password are set
    air_quality: SourceCoordinator | None = None  # only with the Google server key
    last_plan: dict[str, Any] | None = None  # full result incl. geometry, for the map
    feedback: FeedbackStore | None = None
    saved_plans: SavedPlansStore | None = None
    track_cache: dict = field(default_factory=dict)  # Transitous vehicle lists per box and 10 minutes


type HmConfigEntry = ConfigEntry[HmData]


def settings(entry: ConfigEntry) -> dict[str, Any]:
    """Options override the data given at setup."""
    return {**entry.data, **entry.options}


def parse_stops(raw: str | None) -> list[str]:
    seen: list[str] = []
    for part in (raw or "").split(","):
        name = part.strip()
        if name and name.lower() not in (s.lower() for s in seen):
            seen.append(name)
    return seen


def home_location(hass: HomeAssistant) -> tuple[float, float]:
    zone = hass.states.get("zone.home")
    if zone is not None and has_location(zone):
        return float(zone.attributes["latitude"]), float(zone.attributes["longitude"])
    return hass.config.latitude, hass.config.longitude


def resolve_place(hass: HomeAssistant, value: str | None) -> str | tuple[float, float] | Place:
    """Free text stays text (geocoded later); "lat,lon" becomes coordinates; located entities keep their name."""
    if value is None or not value.strip():
        zone = hass.states.get("zone.home")
        lat, lon = home_location(hass)
        return Place(zone.name if zone is not None else "Home", lat, lon)
    text = value.strip()
    if m := _LATLON.match(text):
        return float(m[1]), float(m[2])
    if _ENTITY_ID.match(text):
        state = hass.states.get(text)
        if state is None or not has_location(state):
            raise ValueError(f"Entity {text} not found or has no latitude/longitude")
        return Place(state.name, float(state.attributes["latitude"]), float(state.attributes["longitude"]))
    return text


def party_members(entry: ConfigEntry) -> list[tuple[str, str]]:
    try:
        return parse_party_members(settings(entry).get(CONF_PARTY_MEMBERS))
    except ValueError:  # the flow validates; a hand-edited entry just has no party
        return []


def party_rules(entry: ConfigEntry) -> list[dict[str, Any]]:
    """The destination rules for the map endpoint: [{key, members}]."""
    try:
        names = [n for n, _ in parse_party_members(settings(entry).get(CONF_PARTY_MEMBERS))]
        return [{"key": k, "members": m} for k, m in parse_party_rules(settings(entry).get(CONF_PARTY_RULES), names)]
    except ValueError:
        return []


def party_roster(entry: ConfigEntry) -> list[dict[str, str]]:
    """The members with their panel icon, for the map endpoint."""
    try:
        return [{"name": n, "kind": k, "icon": i} for n, k, i in parse_party(settings(entry).get(CONF_PARTY_MEMBERS))]
    except ValueError:
        return []


def entry_contact(entry: ConfigEntry) -> str | None:
    return settings(entry).get(CONF_CONTACT) or None


def google_server_key(entry: ConfigEntry) -> str | None:
    return (settings(entry).get(CONF_GOOGLE_SERVER_API_KEY) or "").strip() or None


def build_cambio_account(session, entry: ConfigEntry) -> CambioAccount | None:
    s = settings(entry)
    if s.get(CONF_CAMBIO_USERNAME) and s.get(CONF_CAMBIO_PASSWORD):
        return CambioAccount(session, s[CONF_CAMBIO_USERNAME], s[CONF_CAMBIO_PASSWORD],
                             s.get(CONF_CAMBIO_PIN) or None, entry_contact(entry))
    return None


def stadtrad_headers(entry: ConfigEntry) -> dict[str, str] | None:
    s = settings(entry)
    if s.get(CONF_STADTRAD_CLIENT_ID) and s.get(CONF_STADTRAD_API_KEY):
        return {"DB-Client-Id": s[CONF_STADTRAD_CLIENT_ID], "DB-Api-Key": s[CONF_STADTRAD_API_KEY]}
    return None


async def resolve_stop(client: TransitousClient, text: str) -> dict[str, Any]:
    """Geocode a stop name to a stop id."""
    stops = await client.geocode_stops(text)
    if not stops:
        raise ValueError(f"No stop found for {text!r}")
    return stops[0]



def _numeric(state) -> float | None:
    try:
        return float(state.state)
    except (TypeError, ValueError):
        return None


def _last_numeric(hass: HomeAssistant, entity_id: str, until: datetime) -> tuple[float, datetime] | None:
    """Newest numeric value of the last 7 days from the recorder, and when it stopped being current
    (the next state's time). Runs in the executor."""
    from homeassistant.components.recorder import history

    states = history.get_significant_states(
        hass, until - timedelta(days=7), until, [entity_id], None, True, False, False, True).get(entity_id, [])
    for i in range(len(states) - 1, -1, -1):
        if (value := _numeric(states[i])) is not None:
            end = states[i + 1].last_updated if i + 1 < len(states) else states[i].last_updated
            return value, end
    return None


async def bike_battery(hass: HomeAssistant, entry: ConfigEntry) -> BikeBattery | None:
    """Last known charge of the cargo bike. The sensor is unknown while the bike is away, so then the
    recorder gives the last value and its age."""
    s = settings(entry)
    entity_id = (s.get(CONF_BIKE_BATTERY) or "").strip()
    if not entity_id:
        return None
    rng = float(s.get(CONF_BIKE_RANGE_KM) or DEFAULT_BIKE_RANGE_KM)
    state = hass.states.get(entity_id)
    if state is not None and (live := _numeric(state)) is not None:
        return BikeBattery(live, 0, rng)
    found = await get_instance(hass).async_add_executor_job(_last_numeric, hass, entity_id, dt_util.utcnow())
    if found is None:
        return None
    return BikeBattery(found[0], max(0, int((dt_util.utcnow() - found[1]).total_seconds())), rng)
