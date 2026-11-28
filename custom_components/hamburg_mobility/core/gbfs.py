"""Generic GBFS client (v2.x and v3.x), used for Getaround and StadtRAD."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import aiohttp

from .geo import haversine_m
from .models import _Serializable
from .transitous import USER_AGENT

GETAROUND_HAMBURG = "https://getaround.com/gbfs/v3/hamburg/gbfs"
# Needs DB-Client-Id and DB-Api-Key headers (DB API Marketplace).
STADTRAD_HAMBURG = (
    "https://apis.deutschebahn.com/db-api-marketplace/apis/shared-mobility-gbfs/v2/de/StadtRadHamburg/gbfs"
)


# Feeds that change rarely; fetched once a day (DB API Free-Plan: 1,000 calls per day).
_STATIC_FEEDS = {"station_information", "vehicle_types", "system_information"}
_STATIC_TTL_S = 24 * 3600


@dataclass
class GbfsVehicle(_Serializable):
    id: str
    lat: float
    lon: float
    type_id: str | None
    type_name: str | None
    form_factor: str | None
    propulsion: str | None
    seats: int | None
    reserved: bool
    disabled: bool
    rent_url: str | None


@dataclass
class GbfsStation(_Serializable):
    id: str
    name: str
    lat: float
    lon: float
    vehicles_available: int | None
    docks_available: int | None


def _text(value: Any) -> str | None:
    """v3 names are [{text, language}], v2 names are plain strings."""
    if isinstance(value, list):
        pick = next((v for v in value if v.get("language", "").startswith("en")), value[0] if value else None)
        return pick.get("text") if pick else None
    return value


class GbfsClient:
    def __init__(self, session: aiohttp.ClientSession, discovery_url: str,
                 headers: dict[str, str] | None = None, contact: str | None = None) -> None:
        self._session, self._url = session, discovery_url
        self._headers = {"User-Agent": f"{USER_AGENT} {contact}" if contact else USER_AGENT, **(headers or {})}
        self._feeds: dict[str, str] | None = None
        self._static: dict[str, tuple[float, dict[str, Any]]] = {}

    async def _json(self, url: str) -> dict[str, Any]:
        async with self._session.get(url, headers=self._headers,
                                     timeout=aiohttp.ClientTimeout(total=30)) as resp:
            resp.raise_for_status()
            return await resp.json()

    async def _feed(self, *names: str) -> dict[str, Any] | None:
        if self._feeds is None:
            disc = (await self._json(self._url))["data"]
            # v2: data -> {language: {feeds}}; v3: data -> {feeds}
            feeds = disc.get("feeds") or next(iter(disc.values()))["feeds"]
            self._feeds = {f["name"]: f["url"] for f in feeds}
        for name in names:
            if name not in self._feeds:
                continue
            if name in _STATIC_FEEDS:
                hit = self._static.get(name)
                if hit and time.monotonic() - hit[0] < _STATIC_TTL_S:
                    return hit[1]
            data = (await self._json(self._feeds[name]))["data"]
            if name in _STATIC_FEEDS:
                self._static[name] = (time.monotonic(), data)
            return data
        return None

    async def vehicles(self) -> list[GbfsVehicle]:
        # v3 calls the feed vehicle_status, v2 calls it free_bike_status.
        data = await self._feed("vehicle_status", "free_bike_status")
        types_data = await self._feed("vehicle_types")
        types = {t["vehicle_type_id"]: t for t in (types_data or {}).get("vehicle_types", [])}
        out = []
        for v in (data or {}).get("vehicles") or (data or {}).get("bikes") or []:
            t = types.get(v.get("vehicle_type_id"), {})
            uris = v.get("rental_uris") or {}
            out.append(GbfsVehicle(
                id=str(v.get("vehicle_id") or v.get("bike_id")), lat=v["lat"], lon=v["lon"],
                type_id=v.get("vehicle_type_id"), type_name=_text(t.get("name")),
                form_factor=t.get("form_factor"), propulsion=t.get("propulsion_type"),
                seats=t.get("rider_capacity"),
                reserved=bool(v.get("is_reserved")), disabled=bool(v.get("is_disabled")),
                rent_url=uris.get("web"),
            ))
        return out

    async def stations(self) -> list[GbfsStation]:
        info = await self._feed("station_information")
        status = await self._feed("station_status")
        live = {s["station_id"]: s for s in (status or {}).get("stations", [])}
        out = []
        for s in (info or {}).get("stations", []):
            st = live.get(s["station_id"], {})
            out.append(GbfsStation(
                id=str(s["station_id"]), name=_text(s.get("name")) or "", lat=s["lat"], lon=s["lon"],
                vehicles_available=st.get("num_vehicles_available", st.get("num_bikes_available")),
                docks_available=st.get("num_docks_available"),
            ))
        return out

    async def nearby(self, lat: float, lon: float, radius_m: float) -> list[dict[str, Any]]:
        """Available vehicles and stations within radius_m, nearest first (`distance_m`)."""
        found = []
        for kind, items in (("vehicle", await self.vehicles()), ("station", await self.stations())):
            for it in items:
                if kind == "vehicle" and (it.reserved or it.disabled):
                    continue
                d = haversine_m(lat, lon, it.lat, it.lon)
                if d <= radius_m:
                    found.append({**it.to_dict(), "kind": kind, "distance_m": round(d)})
        return sorted(found, key=lambda x: x["distance_m"])
