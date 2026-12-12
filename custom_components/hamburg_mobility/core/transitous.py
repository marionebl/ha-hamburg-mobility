"""Async client for Transitous (public MOTIS 2 server, API v6)."""
from __future__ import annotations

import re
import time as _time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import aiohttp

from .geo import decode_polyline, haversine_m
from .models import Departure, Leg, Place
from .rules import BERLIN

BASE_URL = "https://api.transitous.org/api"
USER_AGENT = "ha-hamburg-mobility/0.1 (+https://github.com/marionebl/ha-hamburg-mobility)"
HAMBURG_BIAS = "53.55,10.0"
_GEOCODE_TTL_S = 24 * 3600
_GEOCODE_CACHE: dict[str, tuple[float, list[Place]]] = {}  # module level: survives client re-creation

_MODE_CATEGORY = {
    "WALK": "walk", "BIKE": "bike", "CAR": "car",
    "SUBWAY": "u_bahn", "SUBURBAN": "s_bahn", "BUS": "bus", "FERRY": "ferry",
    "REGIONAL_RAIL": "regional_rail", "REGIONAL_FAST_RAIL": "regional_rail",
    "HIGHSPEED_RAIL": "long_distance", "LONG_DISTANCE": "long_distance", "NIGHT_RAIL": "long_distance",
}
_A_BAHN_LINE = re.compile(r"^A\d+$")


class TransitousError(Exception):
    pass


def categorize(mode: str, line: str | None, agency: str | None) -> str:
    # MOTIS reports AKN lines (A1/A2/A3) as REGIONAL_RAIL, so they are detected by name.
    if line and _A_BAHN_LINE.match(line) and (agency is None or "AKN" in agency.upper()):
        return "a_bahn"
    return _MODE_CATEGORY.get(mode, "other_transit")


def _dt(value: str) -> datetime:
    return datetime.fromisoformat(value).astimezone(BERLIN)


def _place(raw: dict[str, Any], labels: dict[str, str]) -> Place:
    name = raw.get("name", "")
    return Place(labels.get(name, name), raw["lat"], raw["lon"])  # "START"/"END" are MOTIS placeholders


def parse_leg(raw: dict[str, Any], labels: dict[str, str] | None = None) -> Leg:
    labels = labels or {}
    mode = raw["mode"]
    line = raw.get("routeShortName") or raw.get("displayName")
    geom = raw.get("legGeometry") or {}
    geometry = decode_polyline(geom["points"], geom.get("precision", 6)) if geom.get("points") else []
    distance = raw.get("distance")
    if distance is None:  # transit legs carry no distance
        distance = sum(haversine_m(*a, *b) for a, b in zip(geometry, geometry[1:]))
    return Leg(
        mode=mode,
        category=categorize(mode, raw.get("routeShortName"), raw.get("agencyName")),
        start=_dt(raw["startTime"]),
        end=_dt(raw["endTime"]),
        duration_s=int(raw["duration"]),
        distance_m=float(distance),
        from_place=_place(raw["from"], labels),
        to_place=_place(raw["to"], labels),
        line=line if mode not in ("WALK", "BIKE", "CAR") else None,
        headsign=raw.get("headsign") or None,
        geometry=geometry,
        route_color=raw.get("routeColor") or None,
        route_text_color=raw.get("routeTextColor") or None,
        # MOTIS lists only the stops between boarding and alighting, so riding N stops means N-1 intermediates.
        stops=len(raw["intermediateStops"]) + 1 if raw.get("intermediateStops") is not None else None,
    )


@dataclass
class PlanResult:
    itineraries: list[list[Leg]] = field(default_factory=list)  # transit connections
    direct: list[list[Leg]] = field(default_factory=list)  # non-transit connections


class TransitousClient:
    def __init__(self, session: aiohttp.ClientSession, contact: str | None = None,
                 base_url: str = BASE_URL) -> None:
        self._session = session
        self._base = base_url
        self._headers = {"User-Agent": f"{USER_AGENT} {contact}" if contact else USER_AGENT}

    async def _get(self, path: str, params: dict[str, Any]) -> Any:
        try:
            async with self._session.get(
                f"{self._base}{path}", params=params, headers=self._headers,
                timeout=aiohttp.ClientTimeout(total=60),
            ) as resp:
                if resp.status != 200:
                    raise TransitousError(f"Transitous {path} returned HTTP {resp.status}")
                return await resp.json()
        except aiohttp.ClientError as err:
            raise TransitousError(f"Transitous {path} failed: {err}") from err

    async def geocode(self, text: str, n: int = 5) -> list[Place]:
        key = f"{text.strip().lower()}|{n}"
        cached = _GEOCODE_CACHE.get(key)
        if cached and _time.monotonic() - cached[0] < _GEOCODE_TTL_S:
            return cached[1]
        data = await self._get("/v1/geocode", {"text": text, "place": HAMBURG_BIAS, "numResults": n})
        if data and not _in_hamburg(data[0]):
            # The bias is soft: promote a Hamburg hit that has the same name as the top hit.
            top = data[0].get("name", "").lower()
            same = [r for r in data if _in_hamburg(r) and r.get("name", "").lower() == top]
            if same:
                data = same + [r for r in data if r not in same]
        places = [Place(r["name"], r["lat"], r["lon"]) for r in data]
        _GEOCODE_CACHE[key] = (_time.monotonic(), places)
        return places

    async def reverse_geocode(self, lat: float, lon: float) -> tuple[Place | None, Place | None]:
        """The nearest ground transit stop and the nearest other result, for a point the router cannot snap to.
        Flight-data stops (no modes, or only AIRPLANE) are not ground stops: an airport has them on the apron."""
        data = await self._get("/v1/reverse-geocode", {"place": f"{lat},{lon}"})
        ground = lambda r: r.get("type") == "STOP" and ("modes" not in r or set(r["modes"]) - {"AIRPLANE"})  # noqa: E731
        stop = next((r for r in data if ground(r)), None)
        other = next((r for r in data if not ground(r)), None)
        as_place = lambda r: Place(r["name"], r["lat"], r["lon"]) if r else None  # noqa: E731
        return as_place(stop), as_place(other)

    async def geocode_stops(self, text: str, n: int = 5) -> list[dict[str, Any]]:
        """Stops with their id (needed for stoptimes), Hamburg stops first."""
        data = await self._get("/v1/geocode", {"text": text, "place": HAMBURG_BIAS, "numResults": n,
                                               "type": "STOP"})
        stops = [r for r in data if r.get("type") == "STOP"]
        stops.sort(key=lambda r: not _in_hamburg(r))
        return [{"id": r["id"], "name": r["name"], "lat": r["lat"], "lon": r["lon"]} for r in stops]

    async def plan(
        self, origin: Place, destination: Place, when: datetime, arrive_by: bool = False, *,
        transit: bool = True, direct_modes: str = "WALK",
        pre_modes: str = "WALK", post_modes: str = "WALK",
        max_direct_s: int | None = None, max_prepost_s: int | None = None,
        transit_modes: str | None = None,
    ) -> PlanResult:
        when = when.replace(tzinfo=BERLIN) if when.tzinfo is None else when
        params: dict[str, Any] = {
            "fromPlace": f"{origin.lat},{origin.lon}",
            "toPlace": f"{destination.lat},{destination.lon}",
            "time": when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "arriveBy": "true" if arrive_by else "false",
            "directModes": direct_modes,
            "preTransitModes": pre_modes,
            "postTransitModes": post_modes,
        }
        if not transit:
            params["transitModes"] = ""  # empty list disables transit routing
        elif transit_modes:
            params["transitModes"] = transit_modes
        if max_direct_s:
            params["maxDirectTime"] = max_direct_s
        if max_prepost_s:
            params["maxPreTransitTime"] = params["maxPostTransitTime"] = max_prepost_s
        data = await self._get("/v6/plan", params)
        labels = {"START": origin.name, "END": destination.name}
        convert = lambda its: [[parse_leg(l, labels) for l in it["legs"]] for it in its]  # noqa: E731
        return PlanResult(convert(data.get("itineraries", [])), convert(data.get("direct", [])))

    async def map_trips(self, south_west: tuple[float, float], north_east: tuple[float, float],
                        start: datetime, end: datetime) -> list[dict[str, Any]]:
        """Vehicle segments (one per stop pair) with times, real-time flag and geometry in a box and time window."""
        iso = lambda d: d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
        return await self._get("/v5/map/trips", {
            "min": f"{south_west[0]:.5f},{south_west[1]:.5f}", "max": f"{north_east[0]:.5f},{north_east[1]:.5f}",
            "startTime": iso(start), "endTime": iso(end), "zoom": 14,
        })

    async def trip(self, trip_id: str) -> dict[str, Any]:
        """One vehicle run with its stops and real-time state."""
        return await self._get("/v5/trip", {"tripId": trip_id})

    async def stoptimes(self, stop_id: str, n: int = 5, when: datetime | None = None) -> list[Departure]:
        params: dict[str, Any] = {"stopId": stop_id, "n": n}
        if when:
            when = when.replace(tzinfo=BERLIN) if when.tzinfo is None else when
            params["time"] = when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        data = await self._get("/v6/stoptimes", params)
        out = []
        for st in data.get("stopTimes", []):
            place = st["place"]
            line = st.get("routeShortName") or st.get("displayName")
            out.append(Departure(
                line=line, headsign=st.get("headsign"), mode=st["mode"],
                category=categorize(st["mode"], st.get("routeShortName"), st.get("agencyName")),
                departure=_dt(place.get("departure") or place["arrival"]),
                scheduled_departure=_dt(place.get("scheduledDeparture") or place["scheduledArrival"]),
                real_time=bool(st.get("realTime")), track=place.get("track"),
            ))
        return out


def _in_hamburg(result: dict[str, Any]) -> bool:
    return any(a.get("name") == "Hamburg" and a.get("adminLevel") == 4.0 for a in result.get("areas", []))
