"""Deep link into the bahn.de booking search for the Deutsche Bahn part of an option.

bahn.de only shows results when the link carries HAFAS station ids. Its own station search (which would return them)
answers 403 OPS_BLOCKED to scripted clients, so the ids are built offline: the leg's place is matched by coordinates
against a bundled table of German stations with their EVA numbers (data/db_stations.csv.gz, see data/NOTICE). When a
station is not within reach there is no link: bahn.de ignores a names-only link (no connections, today's date)."""
from __future__ import annotations

import asyncio
import csv
import functools
import gzip
import io
import math
import pathlib
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import quote

from .geo import haversine_m
from .models import Option
from .rules import BERLIN

SEARCH_URL = "https://www.bahn.de/buchung/fahrplan/suche#"
DATA_FILE = pathlib.Path(__file__).parent / "data" / "db_stations.csv.gz"
MAX_STATION_M = 400
_RAIL = frozenset({"long_distance", "regional_rail"})
MAX_WALK_S = 10 * 60  # a walk this short between two rail legs does not end the journey
_ADULT = "13:16:KLASSENLOS"  # bahn.de traveller code for adults, second class (children codes are not known)


@dataclass(frozen=True)
class Station:
    id: str  # HAFAS id
    ext_id: str  # EVA number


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


@functools.lru_cache(maxsize=1)
def load_stations() -> tuple[tuple[str, float, float, str], ...]:
    """The bundled table as (name, lat, lon, eva). Reads a file: from async code call it in an executor."""
    with gzip.open(DATA_FILE, "rb") as f:
        rows = csv.reader(io.TextIOWrapper(f, encoding="utf-8", newline=""), delimiter=";")
        next(rows)
        return tuple((n, float(la), float(lo), eva) for n, la, lo, eva in rows)


def _rank(station_name: str, wanted: str) -> int:
    a, b = station_name.casefold(), wanted.casefold().strip()
    return 0 if a == b else 1 if b and (a.startswith(b) or b.startswith(a)) else 2


def nearest_station(lat: float, lon: float, name: str = "") -> Station | None:
    """Station within MAX_STATION_M of the point. An exact name match wins over a prefix match ("Hamburg Hbf" over
    "Hamburg Hbf (S-Bahn)"), a prefix match over any other name; ties go to the closer one."""
    dlat = MAX_STATION_M / 111_000
    dlon = dlat / max(math.cos(math.radians(lat)), 0.01)
    best = None
    for st_name, la, lo, eva in load_stations():
        if abs(la - lat) > dlat or abs(lo - lon) > dlon:
            continue
        d = haversine_m(lat, lon, la, lo)
        if d <= MAX_STATION_M and (best is None or (_rank(st_name, name), d) < best[0]):
            best = ((_rank(st_name, name), d), st_name, la, lo, eva)
    if best is None:
        return None
    _, st_name, la, lo, eva = best
    return Station(f"A=1@O={st_name}@X={round(lo * 1e6)}@Y={round(la * 1e6)}@U=80@L={eva}@", eva)


def closest_station(lat: float, lon: float, max_m: float) -> tuple[str, float, float] | None:
    """(name, lat, lon) of the closest station within max_m. Reads the table: from async code use an executor."""
    best = min(((haversine_m(lat, lon, la, lo), n, la, lo) for n, la, lo, _ in load_stations()
                if abs(la - lat) < 0.05 and abs(lo - lon) < 0.08), default=None)
    return best[1:] if best and best[0] <= max_m else None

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


async def attach_db_booking(options: list[Option], adults: int) -> None:
    """Set option.db_booking where the option has a DB train."""
    spans = [(o, rail_span(o)) for o in options]
    spans = [(o, s) for o, s in spans if s]
    if not spans:
        return
    await asyncio.get_running_loop().run_in_executor(None, load_stations)  # file IO off the event loop
    for o, (a, b) in spans:
        start, end = o.legs[a], o.legs[b]
        dep = start.start.astimezone(BERLIN) if start.start.tzinfo else start.start
        f, t = start.from_place, end.to_place
        fs, ts = nearest_station(f.lat, f.lon, f.name), nearest_station(t.lat, t.lon, t.name)
        if not (fs and ts):
            continue  # a link without station ids shows "Keine Verbindungen" and today's date, so offer none
        o.db_booking = {
            "url": build_url(f.name, t.name, dep, adults, fs, ts),
            "from": f.name, "to": t.name, "departure": dep.replace(tzinfo=None).isoformat(timespec="seconds"),
        }
