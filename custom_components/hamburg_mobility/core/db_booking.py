"""Deep link into the bahn.de booking search for the Deutsche Bahn part of an option.

bahn.de only shows results when the link carries the station ids, which its own station search returns; when that
lookup fails the link still carries names and time and the user picks the stations on bahn.de."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import quote

import aiohttp

from .models import Option
from .rules import BERLIN

_LOGGER = logging.getLogger(__name__)

SEARCH_URL = "https://www.bahn.de/buchung/fahrplan/suche#"
ORTE_URL = "https://www.bahn.de/web/api/reiseloesung/orte"
_RAIL = frozenset({"long_distance", "regional_rail"})
MAX_WALK_S = 10 * 60  # a walk this short between two rail legs does not end the journey
_TIMEOUT = aiohttp.ClientTimeout(total=5)
_ADULT = "13:16:KLASSENLOS"  # bahn.de traveller code for adults, second class (children codes are not known)


@dataclass(frozen=True)
class Station:
    id: str  # HAFAS id
    ext_id: str  # EVA number


_STATIONS: dict[str, Station] = {}  # by searched name; only hits are kept, so a failed lookup is retried later


def rail_span(option: Option) -> tuple[int, int] | None:
    """Indexes (first, last) of the DB rail part: from the first long-distance leg over adjacent rail legs.
    Short walks between rail legs keep the chain; no long-distance leg means no span."""
    legs = option.legs
    first = next((i for i, l in enumerate(legs) if l.category == "long_distance"), None)
    if first is None:
        return None

    def reach(start: int, step: int) -> int:
        end, i = start, start + step
        while 0 <= i < len(legs):
            if legs[i].category in _RAIL:
                end = i
            elif not (legs[i].category == "walk" and legs[i].duration_s <= MAX_WALK_S):
                break
            i += step
        return end

    return reach(first, -1), reach(first, 1)


async def lookup_station(session: aiohttp.ClientSession, name: str) -> Station | None:
    if name in _STATIONS:
        return _STATIONS[name]
    try:
        async with session.get(ORTE_URL, params={"suchbegriff": name, "typ": "ALL", "limit": "10"},
                               headers={"Accept": "application/json"}, timeout=_TIMEOUT) as resp:
            resp.raise_for_status()
            hits = await resp.json(content_type=None)
        hit = next(h for h in hits if h.get("type") == "ST" and h.get("id") and h.get("extId"))
    except (aiohttp.ClientError, TimeoutError, ValueError, StopIteration, TypeError, AttributeError) as err:
        _LOGGER.debug("bahn.de station lookup for %r failed: %s", name, repr(err))
        return None
    _STATIONS[name] = Station(hit["id"], str(hit["extId"]))
    return _STATIONS[name]


def build_url(origin: str, destination: str, departure: datetime, adults: int,
              origin_station: Station | None = None, destination_station: Station | None = None) -> str:
    """departure is local time; its offset, if any, is dropped."""
    q = lambda v: quote(str(v), safe="")  # noqa: E731
    parts = [("sts", "true"), ("so", q(origin)), ("zo", q(destination)), ("kl", "2"), ("r", q(f"{_ADULT}:{max(adults, 1)}"))]
    if origin_station and destination_station:
        parts += [("soid", q(origin_station.id)), ("zoid", q(destination_station.id)), ("sot", "ST"), ("zot", "ST"),
                  ("soei", q(origin_station.ext_id)), ("zoei", q(destination_station.ext_id))]
    parts += [("hd", q(departure.replace(tzinfo=None).isoformat(timespec="seconds"))), ("hza", "D"), ("ar", "false"),
              ("s", "true"), ("d", "false"), ("hz", "%5B%5D"), ("fm", "false"), ("bp", "false")]
    return SEARCH_URL + "&".join(f"{k}={v}" for k, v in parts)


async def attach_db_booking(session: aiohttp.ClientSession, options: list[Option], adults: int) -> None:
    """Set option.db_booking where the option has a DB train. Each distinct station name is looked up once."""
    spans = [(o, rail_span(o)) for o in options]
    spans = [(o, s) for o, s in spans if s]
    if not spans:
        return
    names = list(dict.fromkeys(n for o, (a, b) in spans for n in (o.legs[a].from_place.name, o.legs[b].to_place.name)))
    found = dict(zip(names, await asyncio.gather(*(lookup_station(session, n) for n in names))))
    for o, (a, b) in spans:
        start, end = o.legs[a], o.legs[b]
        dep = start.start.astimezone(BERLIN) if start.start.tzinfo else start.start
        o.db_booking = {
            "url": build_url(start.from_place.name, end.to_place.name, dep, adults,
                             found[start.from_place.name], found[end.to_place.name]),
            "from": start.from_place.name, "to": end.to_place.name, "departure": dep.replace(tzinfo=None).isoformat(timespec="seconds"),
        }
