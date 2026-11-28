"""Google Maps Platform client for a server-side key: Places text search, Routes, Air Quality.

Every failure becomes GoogleError; messages never contain the key (it travels in a header only).
"""
from __future__ import annotations

import asyncio
import time as _time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import aiohttp

from .geo import decode_polyline
from .models import Place

PLACES_URL = "https://places.googleapis.com/v1/places:searchText"
ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
AIR_QUALITY_URL = "https://airquality.googleapis.com/v1/currentConditions:lookup"
# Smallest masks that carry what we use; displayName + location bill as Text Search Pro.
PLACES_MASK = "places.displayName,places.location"
ROUTES_MASK = "routes.duration,routes.distanceMeters,routes.polyline.encodedPolyline"
HAMBURG_CENTER = {"latitude": 53.55, "longitude": 10.0}
HAMBURG_BIAS_RADIUS_M = 50000.0
_PLACE_TTL_S = 24 * 3600
_PLACE_CACHE: dict[str, tuple[float, Place | None]] = {}  # module level: survives client re-creation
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
