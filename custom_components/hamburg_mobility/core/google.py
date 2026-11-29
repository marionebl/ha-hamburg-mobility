"""Google Maps Platform client for a server-side key: Places text search, Routes, Air Quality.

Every failure becomes GoogleError; messages never contain the key (it travels in a header only).
"""
from __future__ import annotations

import asyncio
import re
import time as _time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import aiohttp

from .geo import decode_polyline
from .models import Place

PLACES_URL = "https://places.googleapis.com/v1/places:searchText"
AUTOCOMPLETE_URL = "https://places.googleapis.com/v1/places:autocomplete"
PLACE_DETAILS_URL = "https://places.googleapis.com/v1/places/"
PLACE_DETAILS_MASK = "displayName,location,types"
ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
NEARBY_URL = "https://places.googleapis.com/v1/places:searchNearby"
RENTAL_RADIUS_M = 600.0
AIR_QUALITY_URL = "https://airquality.googleapis.com/v1/currentConditions:lookup"
# Smallest masks that carry what we use; displayName + location bill as Text Search Pro.
PLACES_MASK = "places.displayName,places.location"
ROUTES_MASK = "routes.duration,routes.distanceMeters,routes.polyline.encodedPolyline"
HAMBURG_CENTER = {"latitude": 53.55, "longitude": 10.0}
HAMBURG_BIAS_RADIUS_M = 50000.0
_PLACE_ID = re.compile(r"[A-Za-z0-9_-]{1,300}")
_PLACE_TTL_S = 24 * 3600
_PLACE_CACHE: dict[str, tuple[float, Place | None]] = {}  # module level: survives client re-creation
_PLACE_TYPES: dict[str, list[str]] = {}  # place id -> Google types, filled by place_details
_RENTAL_CACHE: dict[tuple[float, float], tuple[float, list[Place]]] = {}  # 24 h, like places
_TIMEOUT = aiohttp.ClientTimeout(total=20)


class GoogleError(Exception):
    pass


@dataclass
class DriveRoute:
    duration_s: int
    distance_m: float
    geometry: list[list[float]]  # [[lat, lon], ...]


class GoogleClient:
    def __init__(self, session: aiohttp.ClientSession, api_key: str) -> None:
        self._session = session
        self._key = api_key

    async def _post(self, url: str, body: dict[str, Any], mask: str | None = None) -> Any:
        headers = {"X-Goog-Api-Key": self._key}
        if mask:
            headers["X-Goog-FieldMask"] = mask
        api = url.split("/")[2].split(".")[0]
        try:
            async with self._session.post(url, json=body, headers=headers, timeout=_TIMEOUT) as resp:
                if resp.status != 200:
                    raise GoogleError(f"Google {api} returned HTTP {resp.status}")
                return await resp.json()
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            raise GoogleError(f"Google {api} failed: {type(err).__name__}") from err

    async def _get(self, url: str, params: dict[str, str], mask: str) -> Any:
        api = url.split("/")[2].split(".")[0]
        try:
            async with self._session.get(url, params=params, headers={"X-Goog-Api-Key": self._key, "X-Goog-FieldMask": mask},
                                         timeout=_TIMEOUT) as resp:
                if resp.status != 200:
                    raise GoogleError(f"Google {api} returned HTTP {resp.status}")
                return await resp.json()
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
            raise GoogleError(f"Google {api} failed: {type(err).__name__}") from err

    async def autocomplete(self, text: str, session_token: str | None = None, center: tuple[float, float] | None = None,
                           n: int = 5) -> list[dict[str, str]]:
        """Places (New) Autocomplete: up to n items {label, secondary, value: "place:<id>"}, biased 50 km around `center`."""
        lat, lon = center or (HAMBURG_CENTER["latitude"], HAMBURG_CENTER["longitude"])
        body: dict[str, Any] = {"input": text, "languageCode": "de",
                                "locationBias": {"circle": {"center": {"latitude": lat, "longitude": lon}, "radius": HAMBURG_BIAS_RADIUS_M}}}
        if session_token:
            body["sessionToken"] = session_token
        data = await self._post(AUTOCOMPLETE_URL, body)
        items = []
        for sug in data.get("suggestions") or []:
            pred = sug.get("placePrediction")
            if not pred or not pred.get("placeId"):
                continue
            fmt = pred.get("structuredFormat") or {}
            label = (fmt.get("mainText") or {}).get("text") or (pred.get("text") or {}).get("text") or ""
            items.append({"label": label, "secondary": (fmt.get("secondaryText") or {}).get("text") or "",
                          "value": f"place:{pred['placeId']}", "types": [t for t in pred.get("types") or [] if isinstance(t, str)]})
        return items[:n]

    async def place_details(self, place_id: str, session_token: str | None = None) -> Place | None:
        """Place Details (New) for an autocomplete id; None when Google does not know it. Cached for 24 h."""
        if not _PLACE_ID.fullmatch(place_id):
            raise GoogleError("Invalid Google place id")
        key = f"id:{place_id}"
        cached = _PLACE_CACHE.get(key)
        if cached and _time.monotonic() - cached[0] < _PLACE_TTL_S:
            return cached[1]
        try:
            data = await self._get(PLACE_DETAILS_URL + place_id, {"sessionToken": session_token} if session_token else {},
                                   PLACE_DETAILS_MASK)
        except GoogleError as err:
            if "HTTP 404" in str(err):
                _PLACE_CACHE[key] = (_time.monotonic(), None)
                return None
            raise
        try:
            loc = data["location"]
            place = Place((data.get("displayName") or {}).get("text") or place_id, float(loc["latitude"]), float(loc["longitude"]))
        except (KeyError, TypeError, ValueError) as err:
            raise GoogleError("Google place details returned an unexpected shape") from err
        _PLACE_CACHE[key] = (_time.monotonic(), place)
        _PLACE_TYPES[place_id] = [t for t in data.get("types") or [] if isinstance(t, str)]  # same 24 h life as the cached place
        return place

    @staticmethod
    def types_for(place_id: str) -> list[str]:
        """Google place types seen by the last place_details call for this id (the panel matches its party rules on them)."""
        return list(_PLACE_TYPES.get(place_id, []))

    async def search_place(self, text: str) -> Place | None:
        """First Text Search hit around Hamburg, or None when Google knows nothing."""
        cache_key = text.strip().lower()
        cached = _PLACE_CACHE.get(cache_key)
        if cached and _time.monotonic() - cached[0] < _PLACE_TTL_S:
            return cached[1]
        data = await self._post(PLACES_URL, {
            "textQuery": text, "languageCode": "de", "regionCode": "DE", "pageSize": 1,
            "locationBias": {"circle": {"center": HAMBURG_CENTER, "radius": HAMBURG_BIAS_RADIUS_M}},
        }, PLACES_MASK)
        place = None
        if hit := (data.get("places") or [None])[0]:
            try:
                loc = hit["location"]
                place = Place((hit.get("displayName") or {}).get("text") or text,
                              float(loc["latitude"]), float(loc["longitude"]))
            except (KeyError, TypeError, ValueError) as err:
                raise GoogleError("Google places returned an unexpected shape") from err
        _PLACE_CACHE[cache_key] = (_time.monotonic(), place)
        return place

    async def drive(self, origin: Place, destination: Place, depart: datetime) -> DriveRoute | None:
        """Traffic-aware drive at `depart`. arrivalTime is not offered for DRIVE, so callers estimate."""
        def waypoint(p: Place) -> dict[str, Any]:
            return {"location": {"latLng": {"latitude": p.lat, "longitude": p.lon}}}

        data = await self._post(ROUTES_URL, {
            "origin": waypoint(origin), "destination": waypoint(destination),
            "travelMode": "DRIVE", "routingPreference": "TRAFFIC_AWARE",
            "departureTime": depart.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }, ROUTES_MASK)
        if not (data.get("routes") or []):
            return None
        try:
            route = data["routes"][0]
            return DriveRoute(
                int(float(route["duration"].rstrip("s"))), float(route["distanceMeters"]),
                decode_polyline(route["polyline"]["encodedPolyline"], 5))  # Google: precision 5
        except (KeyError, TypeError, ValueError, AttributeError) as err:
            raise GoogleError("Google routes returned an unexpected shape") from err

    async def car_rentals_near(self, lat: float, lon: float) -> list[Place]:
        """Up to 3 car rental places within 600 m (Nearby Search), cached for 24 h."""
        key = (round(lat, 3), round(lon, 3))
        cached = _RENTAL_CACHE.get(key)
        if cached and _time.monotonic() - cached[0] < _PLACE_TTL_S:
            return cached[1]
        data = await self._post(NEARBY_URL, {
            "includedTypes": ["car_rental"], "maxResultCount": 3, "languageCode": "de",
            "locationRestriction": {"circle": {"center": {"latitude": lat, "longitude": lon},
                                               "radius": RENTAL_RADIUS_M}},
        }, PLACES_MASK)
        try:
            found = [Place((h.get("displayName") or {}).get("text") or "Car rental",
                           float(h["location"]["latitude"]), float(h["location"]["longitude"]))
                     for h in data.get("places") or []]
        except (KeyError, TypeError, ValueError) as err:
            raise GoogleError("Google places returned an unexpected shape") from err
        _RENTAL_CACHE[key] = (_time.monotonic(), found)
        return found

    async def air_quality(self, lat: float, lon: float) -> dict[str, Any]:
        data = await self._post(AIR_QUALITY_URL, {
            "location": {"latitude": lat, "longitude": lon},
            "extraComputations": ["LOCAL_AQI", "POLLUTANT_CONCENTRATION", "DOMINANT_POLLUTANT_CONCENTRATION"],
            "languageCode": "en",
        })
        return parse_air_quality(data)


def parse_air_quality(data: dict[str, Any]) -> dict[str, Any]:
    indexes = {i.get("code"): i for i in data.get("indexes") or []}
    uaqi = indexes.get("uaqi")
    if not uaqi or "aqi" not in uaqi:
        raise GoogleError("Google air quality returned no Universal AQI")
    local = next((i for c, i in indexes.items() if c != "uaqi" and "aqi" in i), None)
    return {
        "uaqi": uaqi["aqi"], "category": uaqi.get("category"),
        "dominant_pollutant": uaqi.get("dominantPollutant"),
        "local_index": None if local is None else {
            "code": local["code"], "name": local.get("displayName"), "aqi": local["aqi"],
            "category": local.get("category"), "dominant_pollutant": local.get("dominantPollutant")},
        "pollutants": {p["code"]: {"value": (p.get("concentration") or {}).get("value"),
                                   "units": (p.get("concentration") or {}).get("units")}
                       for p in data.get("pollutants") or []},
        "time": data.get("dateTime"),
    }
