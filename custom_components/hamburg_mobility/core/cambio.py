"""Cambio Hamburg stations (station-based car sharing, no live availability)."""
from __future__ import annotations

import time as _time
from dataclasses import dataclass, field
from typing import Any

import aiohttp

from .geo import haversine_m
from .models import _Serializable
from .transitous import USER_AGENT

STATIONS_URL = "https://cwapi.cambio-carsharing.com/pub/HAM/stations"
_TTL_S = 24 * 3600  # Cambio asks for at most one request per 24 h
_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}


@dataclass(frozen=True)
class CapacityProfile:
    seats: int
    bike: bool  # carries a normal bike (about 1.8 m) with seats folded
    cargo_bike: bool  # carries a cargo bike (about 2.4 m)
    small_trunk: bool = False


# Seats come from Cambio's open data descriptions where they state them
# (GET cwapi.cambio-carsharing.com/opendata/v1/mandator/HAM/vehicles, checked 2026-11-28).
# Everything else, and all load sizes (bike / cargo bike), are ASSUMPTIONS from typical models.
CLASS_PROFILES: dict[str, CapacityProfile] = {
    "S Kleinwagen": CapacityProfile(5, False, False, small_trunk=True),  # 5 seats, small trunk: from the user
    "S E-Kleinwagen": CapacityProfile(5, False, False),  # no description; Corsa-e, named in station texts
    "M E-Kompakt": CapacityProfile(5, False, False),  # no description; ID.3-like, ~1.6 m load length folded
    "M Kombi": CapacityProfile(5, True, False),  # "5-Sitzer Kombi": 5 seats stated; ~1.8 m+ folded assumed
    "M Hochdachkombi": CapacityProfile(5, True, False),  # "5-Sitzer Minivan": 5 stated; under 2.4 m assumed
    "M Transporter M": CapacityProfile(2, True, True),  # "2 oder 3-Sitzer": only 2 is guaranteed
    "L Transporter L": CapacityProfile(3, True, True),  # "3-Sitzer Transporter": 3 stated
}
_UNKNOWN_CLASS = CapacityProfile(4, False, False)  # unknown name: assume the smallest, safest case


@dataclass
class VehicleClass(_Serializable):
    id: str | None
    name: str
    seats: int
    bike: bool
    cargo_bike: bool


@dataclass
class CambioStation(_Serializable):
    id: str
    name: str
    lat: float
    lon: float
    vehicle_count: int
    classes: list[VehicleClass] = field(default_factory=list)


def _parse(raw: list[dict[str, Any]]) -> list[CambioStation]:
    out = []
    for s in raw:
        pos = s.get("geoposition") or {}
        if "latitude" not in pos or "longitude" not in pos:
            continue
        classes = []
        for c in s.get("vehicleClasses") or []:  # key is missing on some stations
            name = c.get("displayName") or c.get("name") or ""
            p = CLASS_PROFILES.get(name, _UNKNOWN_CLASS)
            classes.append(VehicleClass(c.get("id"), name, p.seats, p.bike, p.cargo_bike))
        out.append(CambioStation(
            id=str(s.get("id")), name=s.get("displayName") or s.get("name") or "",
            lat=pos["latitude"], lon=pos["longitude"],
            vehicle_count=int(s.get("vehicleCount") or 0), classes=classes,
        ))
    return out


class CambioClient:
    def __init__(self, session: aiohttp.ClientSession, contact: str | None = None,
                 url: str = STATIONS_URL) -> None:
        self._session, self._url = session, url
        self._headers = {"User-Agent": f"{USER_AGENT} {contact}" if contact else USER_AGENT}

    async def stations(self) -> list[CambioStation]:
        cached = _CACHE.get(self._url)
        if not cached or _time.monotonic() - cached[0] > _TTL_S:
            async with self._session.get(self._url, headers=self._headers,
                                         timeout=aiohttp.ClientTimeout(total=30)) as resp:
                resp.raise_for_status()
                cached = (_time.monotonic(), await resp.json())
            _CACHE[self._url] = cached
        return _parse(cached[1])

    async def nearby(self, lat: float, lon: float, radius_m: float) -> list[dict[str, Any]]:
        """Stations within radius_m, nearest first, each as a dict with `distance_m`."""
        found = []
        for s in await self.stations():
            d = haversine_m(lat, lon, s.lat, s.lon)
            if d <= radius_m:
                found.append({**s.to_dict(), "kind": "cambio_station", "distance_m": round(d)})
        return sorted(found, key=lambda x: x["distance_m"])

    def clear_cache(self) -> None:
        _CACHE.pop(self._url, None)
